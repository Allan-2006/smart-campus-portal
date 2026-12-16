const API_BASE = "";
let activeSessionId = null;
let frontDeskCapturedPhotoB64 = "";
let liveScanFailedInSession = false;
const cameraStreams = {};

// ----------------------------------------------------------------------------
// Auth Helpers & Page Initialization
// ----------------------------------------------------------------------------
function getToken() {
  return localStorage.getItem("scp_token");
}

function getUser() {
  try {
    return JSON.parse(localStorage.getItem("scp_user") || "null");
  } catch {
    return null;
  }
}

function authHeaders() {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${getToken()}`,
  };
}

function authBearerOnly() {
  return {
    Authorization: `Bearer ${getToken()}`,
  };
}

function showMessage(elementId, message, isError = false) {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.textContent = message;
  el.className = `alert ${isError ? "alert-error" : "alert-success"}`;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 6000);
}

function switchAuthTab(tab) {
  const loginForm = document.getElementById("loginForm");
  const regForm = document.getElementById("registerForm");
  const tabLogin = document.getElementById("tabLoginBtn");
  const tabReg = document.getElementById("tabRegisterBtn");
  if (!loginForm || !regForm) return;

  if (tab === "register") {
    loginForm.classList.add("hidden");
    regForm.classList.remove("hidden");
    tabLogin.classList.remove("active");
    tabReg.classList.add("active");
  } else {
    regForm.classList.add("hidden");
    loginForm.classList.remove("hidden");
    tabReg.classList.remove("active");
    tabLogin.classList.add("active");
  }
}

function toggleHourField() {
  const role = document.getElementById("regRole")?.value;
  const hourGroup = document.getElementById("hourGroup");
  if (!hourGroup) return;
  hourGroup.style.display = role === "TEACHER" ? "block" : "none";
}

function logout() {
  localStorage.removeItem("scp_token");
  localStorage.removeItem("scp_user");
  window.location.href = "/static/login.html";
}

// ----------------------------------------------------------------------------
// Login & Registration Event Listeners
// ----------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  if (window.location.hash === "#register") {
    switchAuthTab("register");
  }

  const loginForm = document.getElementById("loginForm");
  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const email = document.getElementById("loginEmail").value.trim();
      const password = document.getElementById("loginPassword").value;
      try {
        const res = await fetch(`${API_BASE}/api/auth/login`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Login failed");

        localStorage.setItem("scp_token", data.access_token);
        localStorage.setItem("scp_user", JSON.stringify(data.user));
        window.location.href = "/static/dashboard.html";
      } catch (err) {
        showMessage("authAlert", err.message, true);
      }
    });
  }

  const registerForm = document.getElementById("registerForm");
  if (registerForm) {
    registerForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const role = document.getElementById("regRole").value;
      const payload = {
        full_name: document.getElementById("regName").value.trim(),
        email: document.getElementById("regEmail").value.trim(),
        phone: document.getElementById("regPhone").value.trim(),
        password: document.getElementById("regPassword").value,
        role,
        dept_code: document.getElementById("regDept").value.trim() || "BCA",
        assigned_hour: role === "TEACHER" ? parseInt(document.getElementById("regHour").value, 10) : null,
      };
      try {
        const res = await fetch(`${API_BASE}/api/auth/register`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Registration failed");

        showMessage("authAlert", "Account created! Please sign in now.", false);
        switchAuthTab("login");
        document.getElementById("loginEmail").value = payload.email;
      } catch (err) {
        showMessage("authAlert", err.message, true);
      }
    });
  }

  // Dashboard Bootstrapping
  if (document.body.classList.contains("dash-body")) {
    const token = getToken();
    const user = getUser();
    if (!token || !user) {
      window.location.href = "/static/login.html";
      return;
    }
    document.getElementById("userNameDisplay").textContent = `${user.full_name} (${user.email})`;
    document.getElementById("userRoleBadge").textContent = user.role;
    if (user.assigned_hour) {
      document.getElementById("attHourSelect").value = String(user.assigned_hour);
    }
    if (user.dept_code && document.getElementById("deptConfigCode")) {
      document.getElementById("deptConfigCode").value = user.dept_code;
    }

    lockManualOverride();
    configureRoleNavigation(user);
    initDashboardForms();
    loadCourses();
    loadStudents();
    loadFeesTable();
    loadAttendanceReport();
    loadRoleShortageAlerts(user.role);
    loadDeptWorkingDays();
    loadDailyClassNotes();

    if (user.role === "PRINCIPAL" || user.role === "HOD" || user.role === "TEACHER") {
      refreshFacultyLms();
    }
    if (user.role === "PRINCIPAL" || user.role === "HOD") {
      loadSettings();
    }
    if ((user.role === "STUDENT" || user.role === "PARENT") && user.linked_roll_no) {
      document.getElementById("spLookupId").value = user.linked_roll_no;
      refreshStudentHub();
    }
  }
});

function configureRoleNavigation(user) {
  const role = user.role;
  const hide = (id) => document.getElementById(id)?.classList.add("hidden");

  if (role === "TEACHER") {
    hide("navSettingsBtn");
    hide("navFrontDeskBtn");
  } else if (role === "FRONT_DESK") {
    hide("navAttendanceBtn");
    hide("navFacultyLmsBtn");
    hide("navCoursesBtn");
    hide("navMarksBtn");
    hide("navSettingsBtn");
    showSection("frontDeskSection", document.getElementById("navFrontDeskBtn"));
  } else if (role === "STUDENT" || role === "PARENT") {
    hide("navFrontDeskBtn");
    hide("navAttendanceBtn");
    hide("navFacultyLmsBtn");
    hide("navStudentsBtn");
    hide("navCoursesBtn");
    hide("navMarksBtn");
    hide("navReportsBtn");
    hide("navSettingsBtn");
    showSection("studentPortalSection", document.getElementById("navStudentPortalBtn"));
  }
}

function showSection(sectionId, btnEl) {
  document.querySelectorAll(".panel").forEach((p) => p.classList.add("hidden"));
  document.getElementById(sectionId)?.classList.remove("hidden");
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");
}

// ----------------------------------------------------------------------------
// Manual Override Lock/Unlock Helpers (Only unlocks when Live Scan fails)
// ----------------------------------------------------------------------------
function lockManualOverride() {
  liveScanFailedInSession = false;
  const stuSel = document.getElementById("overrideStudentSelect");
  const statSel = document.getElementById("overrideStatusSelect");
  const btn = document.getElementById("applyOverrideBtn");
  const notice = document.getElementById("manualLockNotice");
  if (stuSel) stuSel.disabled = true;
  if (statSel) statSel.disabled = true;
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Apply Fallback Override (Locked)";
  }
  if (notice) {
    notice.className = "alert alert-error";
    notice.textContent =
      "LOCKED: Manual entry is disabled. Attempt Live Face Scan first—if the camera cannot recognize the student, manual fallback unlocks automatically.";
  }
}

function unlockManualOverride(reasonText) {
  liveScanFailedInSession = true;
  const stuSel = document.getElementById("overrideStudentSelect");
  const statSel = document.getElementById("overrideStatusSelect");
  const btn = document.getElementById("applyOverrideBtn");
  const notice = document.getElementById("manualLockNotice");
  if (stuSel) stuSel.disabled = false;
  if (statSel) statSel.disabled = false;
  if (btn) {
    btn.disabled = false;
    btn.textContent = "Apply Fallback Manual Override";
  }
  if (notice) {
    notice.className = "alert alert-success";
    notice.textContent = `FALLBACK UNLOCKED (${reasonText}): You may now manually record this student's attendance.`;
  }
}

// ----------------------------------------------------------------------------
// High-Speed Webcam Capture Utilities (320x240 Compact Frames)
// ----------------------------------------------------------------------------
async function startCamera(videoId) {
  const video = document.getElementById(videoId);
  if (!video) return;
  try {
    if (cameraStreams[videoId]) {
      cameraStreams[videoId].getTracks().forEach((t) => t.stop());
    }
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 320, height: 240, facingMode: "user" },
      audio: false,
    });
    cameraStreams[videoId] = stream;
    video.srcObject = stream;
    await video.play();
    showMessage("globalToast", "Live camera started.", false);
  } catch (err) {
    showMessage("globalToast", `Camera error: ${err.message}`, true);
  }
}

function grabFrameBase64(videoId, canvasId) {
  const video = document.getElementById(videoId);
  const canvas = document.getElementById(canvasId);
  if (!video || !canvas || !video.videoWidth || video.readyState < 2) return null;
  canvas.width = 320;
  canvas.height = 240;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(video, 0, 0, 320, 240);
  return canvas.toDataURL("image/jpeg", 0.78);
}

// ----------------------------------------------------------------------------
// Front Desk Live Photo Capture, Enrollment & Fees
// ----------------------------------------------------------------------------
function captureFrontDeskLivePhoto() {
  const imgB64 = grabFrameBase64("fdVideo", "fdCanvas");
  if (!imgB64) {
    showMessage("globalToast", "Click 'Start Admission Camera' first and wait for live video.", true);
    return;
  }
  frontDeskCapturedPhotoB64 = imgB64;
  document.getElementById("fdCapturedPreviewImg").src = imgB64;
  document.getElementById("fdPhotoPreviewBox").classList.remove("hidden");

  const submitBtn = document.getElementById("fdEnrollSubmitBtn");
  submitBtn.disabled = false;
  submitBtn.textContent = "Enroll Student & Download Live-Photo ID Card";
  showMessage("globalToast", "Live student photo captured! You can now complete enrollment.", false);
}

function initDashboardForms() {
  const fdForm = document.getElementById("fdEnrollForm");
  if (fdForm) {
    fdForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!frontDeskCapturedPhotoB64) {
        showMessage("globalToast", "Live camera photo capture is mandatory before enrolling.", true);
        return;
      }

      const payload = {
        full_name: document.getElementById("fdFullName").value.trim(),
        department: document.getElementById("fdDepartment").value,
        semester: document.getElementById("fdSemester").value,
        parent_name: document.getElementById("fdParentName").value.trim(),
        parent_phone: document.getElementById("fdParentPhone").value.trim(),
        password: document.getElementById("fdPassword").value.trim() || "Pass@123",
        fee_plan: document.getElementById("fdFeePlan").value,
        initial_fee_status: document.getElementById("fdInitialFeeStatus").value,
        photo_base64: frontDeskCapturedPhotoB64,
      };

      try {
        const res = await fetch(`${API_BASE}/api/frontdesk/enroll`, {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Front Desk enrollment failed");

        const resBox = document.getElementById("fdEnrollResult");
        resBox.innerHTML = `
          <div><strong>Enrolled Permanently with Live Photo!</strong></div>
          <div style="margin:6px 0;">
            Permanent Unique ID (Locked):
            <input type="text" value="${data.unique_id}" readonly style="width:190px; font-weight:700; padding:4px 8px;" />
          </div>
          <div>Student Login: <strong>${data.student_username}</strong> | Parent Login: <strong>${data.parent_username}</strong> | Password: <strong>${data.default_password}</strong></div>
          <div class="btn-row">
            <a href="${data.id_card_pdf_url}" target="_blank" class="btn btn-success btn-sm">Download Live-Photo PDF ID Card</a>
          </div>
        `;
        resBox.classList.remove("hidden");
        showMessage("globalToast", `Student ${data.unique_id} enrolled with live photo!`, false);

        fdForm.reset();
        frontDeskCapturedPhotoB64 = "";
        document.getElementById("fdPhotoPreviewBox").classList.add("hidden");
        const submitBtn = document.getElementById("fdEnrollSubmitBtn");
        submitBtn.disabled = true;
        submitBtn.textContent = "Capture Live Photo First to Enroll & Generate ID";

        loadStudents();
        loadFeesTable();
      } catch (err) {
        showMessage("globalToast", err.message, true);
      }
    });
  }

  // Faculty: Create Assignment with Deadline
  document.getElementById("createAssignmentForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      course_id: parseInt(document.getElementById("assignCourseSelect").value, 10),
      title: document.getElementById("assignTitle").value.trim(),
      description: document.getElementById("assignDesc").value.trim(),
      due_date: document.getElementById("assignDueDate").value,
      max_marks: parseFloat(document.getElementById("assignMaxMarks").value || "20"),
    };
    try {
      const res = await fetch(`${API_BASE}/api/lms/assignments`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to create assignment");
      showMessage("globalToast", data.message, false);
      e.target.reset();
      refreshFacultyLms();
    } catch (err) {
      showMessage("globalToast", err.message, true);
    }
  });

  // Faculty: Publish Module-Wise Subject PDF Notes
  document.getElementById("publishNoteForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("course_id", document.getElementById("noteCourseSelect").value);
    fd.append("module_tag", document.getElementById("noteModuleSelect").value);
    fd.append("topic_title", document.getElementById("noteTopicTitle").value.trim());
    fd.append("summary_text", document.getElementById("noteSummaryText").value.trim());
    fd.append("class_date", document.getElementById("noteClassDate").value);
    const noteFile = document.getElementById("noteFileInput")?.files?.[0];
    if (noteFile) {
      fd.append("file", noteFile);
    }

    try {
      const res = await fetch(`${API_BASE}/api/lms/notes`, {
        method: "POST",
        headers: authBearerOnly(),
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to publish class notes");
      showMessage("globalToast", data.message, false);
      e.target.reset();
      loadDailyClassNotes();
    } catch (err) {
      showMessage("globalToast", err.message, true);
    }
  });

  // Student: Submit Medical / Duty Leave (OD) Condonation Request
  document.getElementById("studentCondonationForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const uid = document.getElementById("spLookupId")?.value.trim();
    const proofFile = document.getElementById("condProofFile")?.files?.[0];
    if (!uid || !proofFile) {
      showMessage("globalToast", "Enter your Student ID above and attach your Medical/OD proof.", true);
      return;
    }
    const fd = new FormData();
    fd.append("student_roll", uid);
    fd.append("leave_date", document.getElementById("condLeaveDate").value);
    fd.append("reason_type", document.getElementById("condReasonType").value);
    fd.append("description", document.getElementById("condDescription").value.trim());
    fd.append("file", proofFile);

    try {
      const res = await fetch(`${API_BASE}/api/lms/condonation`, {
        method: "POST",
        headers: authBearerOnly(),
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Condonation upload failed");
      showMessage("globalToast", data.message, false);
      e.target.reset();
      loadStudentCondonations();
    } catch (err) {
      showMessage("globalToast", err.message, true);
    }
  });

  // Student: Upload Seminar Paper for Teacher & HOD Review
  document.getElementById("studentSeminarForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const uid = document.getElementById("spLookupId")?.value.trim();
    const semFile = document.getElementById("semFileInput")?.files?.[0];
    if (!uid || !semFile) {
      showMessage("globalToast", "Enter your Student ID above and choose a seminar file.", true);
      return;
    }
    const fd = new FormData();
    fd.append("student_roll", uid);
    fd.append("topic_title", document.getElementById("semTopicTitle").value.trim());
    fd.append("abstract_text", document.getElementById("semAbstractText").value.trim());
    fd.append("file", semFile);

    try {
      const res = await fetch(`${API_BASE}/api/lms/seminars`, {
        method: "POST",
        headers: authBearerOnly(),
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Seminar upload failed");
      showMessage("globalToast", data.message, false);
      e.target.reset();
      loadStudentSeminars();
    } catch (err) {
      showMessage("globalToast", err.message, true);
    }
  });

  document.getElementById("addStudentForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      roll_no: document.getElementById("stuRoll").value.trim(),
      full_name: document.getElementById("stuName").value.trim(),
      dept_code: document.getElementById("stuDept").value.trim() || "BCA",
      semester: parseInt(document.getElementById("stuSem").value, 10),
      parent_name: document.getElementById("stuParent").value.trim(),
      parent_whatsapp: document.getElementById("stuWhatsapp").value.trim(),
    };
    try {
      const res = await fetch(`${API_BASE}/api/students`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to add student");
      showMessage("globalToast", `Student ${payload.full_name} added! Now capture live camera photo to unlock ID Card.`, false);
      e.target.reset();
      document.getElementById("stuDept").value = "BCA";
      await loadStudents();
      loadFeesTable();
      document.getElementById("enrollStudentSelect").value = String(data.student_id);
    } catch (err) {
      showMessage("globalToast", err.message, true);
    }
  });

  document.getElementById("addCourseForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      course_code: document.getElementById("courseCode").value.trim(),
      course_name: document.getElementById("courseName").value.trim(),
      dept_code: document.getElementById("courseDept").value.trim() || "BCA",
      semester: parseInt(document.getElementById("courseSem").value, 10),
    };
    try {
      const res = await fetch(`${API_BASE}/api/courses`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to create course");
      showMessage("globalToast", "Course saved successfully.", false);
      e.target.reset();
      document.getElementById("courseDept").value = "BCA";
      loadCourses();
    } catch (err) {
      showMessage("globalToast", err.message, true);
    }
  });

  document.getElementById("marksForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      student_id: parseInt(document.getElementById("marksStudentSelect").value, 10),
      course_id: parseInt(document.getElementById("marksCourseSelect").value, 10),
      exam_type: document.getElementById("marksExamType").value,
      marks_obtained: parseFloat(document.getElementById("marksObtained").value),
      max_marks: parseFloat(document.getElementById("marksMax").value),
    };
    try {
      const res = await fetch(`${API_BASE}/api/marks`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to save marks");
      showMessage("globalToast", data.message, false);
      loadMarkStats();
    } catch (err) {
      showMessage("globalToast", err.message, true);
    }
  });
}

// ----------------------------------------------------------------------------
// Academic LMS Functions (Assignments, Notifications, Class Notes, OD & Seminars)
// ----------------------------------------------------------------------------
async function refreshFacultyLms() {
  loadTeacherNotifications();
  loadFacultyAssignmentsDropdown();
  loadAllCondonations();
  loadAllSeminars();
}

async function loadTeacherNotifications() {
  const box = document.getElementById("teacherNotificationsList");
  if (!box) return;
  try {
    const res = await fetch(`${API_BASE}/api/lms/teacher-notifications`, { headers: authHeaders() });
    if (!res.ok) return;
    const items = await res.json();
    if (items.length === 0) {
      box.innerHTML = `<p class="muted">No assignment submission notifications yet.</p>`;
      return;
    }
    box.innerHTML = items
      .map(
        (n) => `
      <div class="alert-row">
        <span><strong>[${n.course_code}]</strong> ${n.message}</span>
        <span class="muted">${n.created_at}</span>
      </div>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function loadFacultyAssignmentsDropdown() {
  const sel = document.getElementById("reviewAssignmentSelect");
  if (!sel) return;
  try {
    const res = await fetch(`${API_BASE}/api/lms/assignments`, { headers: authHeaders() });
    if (!res.ok) return;
    const list = await res.json();
    sel.innerHTML = list
      .map(
        (a) =>
          `<option value="${a.assignment_id}">${a.course_code}: ${a.title} (Due: ${a.due_date} • ${a.submission_count} submitted)</option>`
      )
      .join("");
    if (list.length > 0) {
      loadSubmissionsForSelectedAssignment();
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadSubmissionsForSelectedAssignment() {
  const aid = document.getElementById("reviewAssignmentSelect")?.value;
  const tbody = document.getElementById("assignmentSubmissionsBody");
  if (!aid || !tbody) return;
  try {
    const res = await fetch(`${API_BASE}/api/lms/assignments/${aid}/submissions`, {
      headers: authHeaders(),
    });
    if (!res.ok) return;
    const subs = await res.json();
    tbody.innerHTML = subs
      .map(
        (s) => `
      <tr>
        <td><strong>${s.roll_no}</strong></td>
        <td>${s.full_name}</td>
        <td><a href="${s.file_url}" target="_blank" class="btn btn-outline btn-sm">${s.original_filename}</a></td>
        <td><span class="badge ${s.submission_status === "ON_TIME" ? "badge-open" : "badge-closed"}">${s.submission_status}</span></td>
        <td><input type="number" id="grade_m_${s.submission_id}" value="${s.marks_awarded ?? ""}" placeholder="/ ${s.max_marks}" style="width:80px;" /></td>
        <td><button class="btn btn-success btn-sm" onclick="gradeSubmission(${s.submission_id})">Save Marks</button></td>
      </tr>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function gradeSubmission(submissionId) {
  const marksVal = parseFloat(document.getElementById(`grade_m_${submissionId}`)?.value);
  if (Number.isNaN(marksVal)) {
    showMessage("globalToast", "Enter valid marks first.", true);
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/api/lms/submissions/${submissionId}/grade`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ marks_awarded: marksVal, teacher_remarks: "Evaluated" }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Grading failed");
    showMessage("globalToast", data.message, false);
    loadMarkStats();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function loadAllCondonations() {
  const tbody = document.getElementById("condonationsTableBody");
  if (!tbody) return;
  try {
    const res = await fetch(`${API_BASE}/api/lms/condonation`, { headers: authHeaders() });
    if (!res.ok) return;
    const list = await res.json();
    tbody.innerHTML = list
      .map(
        (cr) => `
      <tr>
        <td><strong>${cr.roll_no}</strong><br/><span class="muted">${cr.full_name} (${cr.dept_code})</span></td>
        <td><strong>${cr.leave_date}</strong></td>
        <td><strong>${cr.reason_type}</strong><br/><span class="muted">${cr.description || ""}</span></td>
        <td><a href="${cr.proof_url}" target="_blank" class="btn btn-outline btn-sm">${cr.original_filename}</a></td>
        <td><span class="badge ${cr.status === "APPROVED" ? "badge-open" : cr.status === "REJECTED" ? "badge-closed" : "badge-neutral"}">${cr.status}</span></td>
        <td>
          <div class="btn-row" style="margin-top:0;">
            <button class="btn btn-success btn-sm" onclick="reviewCondonation(${cr.condonation_id}, 'APPROVED')">Approve OD</button>
            <button class="btn btn-danger btn-sm" onclick="reviewCondonation(${cr.condonation_id}, 'REJECTED')">Reject</button>
          </div>
        </td>
      </tr>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function reviewCondonation(condonationId, statusVal) {
  try {
    const res = await fetch(`${API_BASE}/api/lms/condonation/${condonationId}/review`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        status: statusVal,
        reviewer_remarks: statusVal === "APPROVED" ? "Medical/OD approved & attendance restored" : "Insufficient proof",
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Condonation review failed");
    showMessage("globalToast", data.message, false);
    loadAllCondonations();
    loadAttendanceReport();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function loadAllSeminars() {
  const tbody = document.getElementById("seminarsTableBody");
  if (!tbody) return;
  try {
    const res = await fetch(`${API_BASE}/api/lms/seminars`, { headers: authHeaders() });
    if (!res.ok) return;
    const list = await res.json();
    tbody.innerHTML = list
      .map(
        (sp) => `
      <tr>
        <td><strong>${sp.roll_no}</strong><br/><span class="muted">${sp.full_name}</span></td>
        <td>${sp.dept_code} - Sem ${sp.semester}</td>
        <td><strong>${sp.topic_title}</strong><br/><span class="muted">${sp.abstract_text || ""}</span></td>
        <td><a href="${sp.file_url}" target="_blank" class="btn btn-outline btn-sm">${sp.original_filename}</a></td>
        <td><span class="badge ${sp.review_status === "APPROVED" ? "badge-open" : sp.review_status === "NEEDS_REVISION" ? "badge-closed" : "badge-neutral"}">${sp.review_status}</span></td>
        <td>
          <div class="btn-row" style="margin-top:0;">
            <button class="btn btn-success btn-sm" onclick="reviewSeminar(${sp.seminar_id}, 'APPROVED')">Approve</button>
            <button class="btn btn-danger btn-sm" onclick="reviewSeminar(${sp.seminar_id}, 'NEEDS_REVISION')">Revision</button>
          </div>
        </td>
      </tr>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function reviewSeminar(seminarId, statusVal) {
  try {
    const res = await fetch(`${API_BASE}/api/lms/seminars/${seminarId}/review`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        review_status: statusVal,
        reviewer_remarks: statusVal === "APPROVED" ? "Approved for seminar presentation" : "Please revise and re-upload",
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Review failed");
    showMessage("globalToast", data.message, false);
    loadAllSeminars();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

// Student Hub Loaders
async function refreshStudentHub() {
  await lookupStudentEligibility();
  await loadStudentAssignments();
  await loadDailyClassNotes();
  await loadStudentCondonations();
  await loadStudentSeminars();
}

async function loadStudentAssignments() {
  const uid = document.getElementById("spLookupId")?.value.trim();
  const container = document.getElementById("studentAssignmentsList");
  if (!container) return;
  try {
    const url = uid
      ? `${API_BASE}/api/lms/assignments?student_roll=${encodeURIComponent(uid)}`
      : `${API_BASE}/api/lms/assignments`;
    const res = await fetch(url, { headers: authHeaders() });
    if (!res.ok) return;
    const list = await res.json();
    if (list.length === 0) {
      container.innerHTML = `<p class="muted">No assignments posted yet.</p>`;
      return;
    }
    container.innerHTML = list
      .map((a) => {
        const sub = a.my_submission;
        const waAlert = a.parent_overdue_whatsapp
          ? `<a href="${a.parent_overdue_whatsapp}" target="_blank" class="btn btn-danger btn-sm">WhatsApp Parent (Overdue)</a>`
          : "";
        const statusBadge = sub
          ? `<span class="badge badge-open">SUBMITTED (${sub.submission_status})${sub.marks_awarded != null ? ` • Score: ${sub.marks_awarded}/${a.max_marks}` : ""}</span>`
          : `<span class="badge ${a.is_overdue ? "badge-closed" : "badge-neutral"}">${a.is_overdue ? "DEADLINE PASSED" : `DUE: ${a.due_date}`}</span> ${waAlert}`;
        return `
        <div class="alert-row" style="flex-wrap:wrap; gap:10px;">
          <div>
            <strong>[${a.course_code}] ${a.title}</strong> — <span class="muted">By ${a.teacher_name || "Faculty"} | Due: <b>${a.due_date}</b></span>
            <div class="muted">${a.description || ""}</div>
          </div>
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            ${statusBadge}
            <input type="file" id="sub_file_${a.assignment_id}" style="width:185px;" />
            <button class="btn btn-primary btn-sm" onclick="submitAssignmentFile(${a.assignment_id})">Submit</button>
          </div>
        </div>`;
      })
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function submitAssignmentFile(assignmentId) {
  const uid = document.getElementById("spLookupId")?.value.trim();
  const fileInput = document.getElementById(`sub_file_${assignmentId}`);
  const file = fileInput?.files?.[0];
  if (!uid || !file) {
    showMessage("globalToast", "Enter your Student ID above and select a file before submitting.", true);
    return;
  }
  const fd = new FormData();
  fd.append("student_roll", uid);
  fd.append("file", file);

  try {
    const res = await fetch(`${API_BASE}/api/lms/assignments/${assignmentId}/submit`, {
      method: "POST",
      headers: authBearerOnly(),
      body: fd,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Assignment submission failed");
    showMessage("globalToast", data.message, false);
    loadStudentAssignments();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function loadDailyClassNotes() {
  const container = document.getElementById("studentClassNotesList");
  if (!container) return;
  const modFilter = document.getElementById("noteModuleFilter")?.value || "ALL";
  try {
    const res = await fetch(
      `${API_BASE}/api/lms/notes?module_tag=${encodeURIComponent(modFilter)}`,
      { headers: authHeaders() }
    );
    if (!res.ok) return;
    const notes = await res.json();
    if (notes.length === 0) {
      container.innerHTML = `<p class="muted">No subject notes uploaded for ${modFilter} yet.</p>`;
      return;
    }
    container.innerHTML = notes
      .map(
        (n) => `
      <div class="alert-row">
        <div>
          <span class="badge badge-neutral">${n.module_tag || "Module 1"}</span>
          <strong>[${n.course_code}] ${n.topic_title}</strong> <span class="muted">(${n.class_date})</span>
          <div class="muted">${n.summary_text} — By ${n.teacher_name || "Teacher"}</div>
        </div>
        ${n.file_url ? `<a href="${n.file_url}" target="_blank" class="btn btn-success btn-sm">Download PDF</a>` : `<span class="muted">Summary Only</span>`}
      </div>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function loadStudentCondonations() {
  const uid = document.getElementById("spLookupId")?.value.trim().toUpperCase();
  const container = document.getElementById("studentCondonationStatusList");
  if (!container) return;
  try {
    const res = await fetch(`${API_BASE}/api/lms/condonation`, { headers: authHeaders() });
    if (!res.ok) return;
    const all = await res.json();
    const mine = uid ? all.filter((c) => c.roll_no.toUpperCase() === uid) : all;
    if (mine.length === 0) {
      container.innerHTML = `<p class="muted">No Medical / OD condonation requests submitted yet.</p>`;
      return;
    }
    container.innerHTML = mine
      .map(
        (cr) => `
      <div class="alert-row">
        <div>
          <strong>${cr.leave_date} (${cr.reason_type})</strong>
          <div class="muted">${cr.reviewer_remarks || "Awaiting HOD approval"}</div>
        </div>
        <span class="badge ${cr.status === "APPROVED" ? "badge-open" : cr.status === "REJECTED" ? "badge-closed" : "badge-neutral"}">${cr.status}</span>
      </div>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

async function loadStudentSeminars() {
  const uid = document.getElementById("spLookupId")?.value.trim().toUpperCase();
  const container = document.getElementById("studentSeminarStatusList");
  if (!container) return;
  try {
    const res = await fetch(`${API_BASE}/api/lms/seminars`, { headers: authHeaders() });
    if (!res.ok) return;
    const all = await res.json();
    const mine = uid ? all.filter((s) => s.roll_no.toUpperCase() === uid) : all;
    if (mine.length === 0) {
      container.innerHTML = `<p class="muted">No seminar papers uploaded yet.</p>`;
      return;
    }
    container.innerHTML = mine
      .map(
        (sp) => `
      <div class="alert-row">
        <div>
          <strong>${sp.topic_title}</strong>
          <div class="muted">${sp.reviewer_remarks || "Awaiting HOD / Teacher review"}</div>
        </div>
        <span class="badge ${sp.review_status === "APPROVED" ? "badge-open" : sp.review_status === "NEEDS_REVISION" ? "badge-closed" : "badge-neutral"}">${sp.review_status}</span>
      </div>`
      )
      .join("");
  } catch (err) {
    console.error(err);
  }
}

// ----------------------------------------------------------------------------
// Fees, Student 75% Predictive Leave Calculator & Exam Hall Ticket PDF
// ----------------------------------------------------------------------------
async function loadFeesTable() {
  const tbody = document.getElementById("feesTableBody");
  if (!tbody) return;
  try {
    const res = await fetch(`${API_BASE}/api/fees/list`, { headers: authHeaders() });
    if (!res.ok) return;
    const rows = await res.json();
    tbody.innerHTML = "";
    rows.forEach((f) => {
      const monthPaid = f.current_month_status === "PAID";
      const semPaid = f.semester_status === "PAID";
      tbody.innerHTML += `
        <tr>
          <td><strong>${f.roll_no}</strong></td>
          <td>${f.full_name}</td>
          <td>${f.fee_plan === "SEMESTER_FULL" ? "Full Semester" : "Monthly ₹5,000"}</td>
          <td><span class="badge ${monthPaid ? "badge-open" : "badge-closed"}">${f.current_month_status}</span></td>
          <td><strong>${f.months_paid} / 6</strong></td>
          <td><span class="badge ${semPaid ? "badge-open" : "badge-closed"}">${f.semester_status}</span></td>
          <td class="muted">${f.last_paid_note}</td>
          <td>
            <div class="btn-row" style="margin-top:0;">
              <button class="btn btn-success btn-sm" onclick="updateStudentFee(${f.student_id}, 'PAY_MONTH_5000')">+₹5,000 Paid</button>
              <button class="btn btn-primary btn-sm" onclick="updateStudentFee(${f.student_id}, 'SET_SEM_PAID')">Sem Paid</button>
              <button class="btn btn-danger btn-sm" onclick="updateStudentFee(${f.student_id}, 'SET_MONTH_UNPAID')">Unpaid</button>
            </div>
          </td>
        </tr>`;
    });
  } catch (err) {
    console.error(err);
  }
}

async function updateStudentFee(studentId, action) {
  try {
    const res = await fetch(`${API_BASE}/api/fees/update`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ student_id: studentId, action }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Fee update failed");
    showMessage("globalToast", data.message, false);
    loadFeesTable();
    loadStudents();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

function downloadEnrolledStudentIdCard() {
  const sid = document.getElementById("enrollStudentSelect")?.value;
  if (!sid) {
    showMessage("globalToast", "Select a student first.", true);
    return;
  }
  window.open(`${API_BASE}/api/frontdesk/id-card/${sid}`, "_blank");
}

function downloadLookupStudentIdCard() {
  const uid = document.getElementById("spLookupId")?.value.trim();
  if (!uid) {
    showMessage("globalToast", "Enter Student ID first.", true);
    return;
  }
  window.open(`${API_BASE}/api/frontdesk/id-card/${encodeURIComponent(uid)}`, "_blank");
}

function downloadExamHallTicket() {
  const uid = document.getElementById("spLookupId")?.value.trim();
  if (!uid) {
    showMessage("globalToast", "Enter Student ID first.", true);
    return;
  }
  window.open(`${API_BASE}/api/student/${encodeURIComponent(uid)}/hall-ticket`, "_blank");
}

async function lookupStudentEligibility() {
  const uid = document.getElementById("spLookupId")?.value.trim();
  if (!uid) {
    showMessage("globalToast", "Enter a Student ID (e.g., KMM-2026-BCA-0001).", true);
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/api/student/${encodeURIComponent(uid)}/eligibility`, {
      headers: authHeaders(),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Student ID not found");

    const el = data.eligibility;
    const fees = data.fees;
    const ht = data.hall_ticket;

    document.getElementById("spPlannedDays").textContent = `${el.planned_working_days} Days`;
    document.getElementById("spPresentTotal").textContent = `${el.present} / ${el.total}`;
    document.getElementById("spLeavesTaken").textContent = `${el.absent} Leaves`;
    document.getElementById("spCurrentPct").textContent = `${el.percentage}%`;
    document.getElementById("spSafeLeavesNow").textContent = `${el.safe_leaves} Leaves`;
    document.getElementById("spRemainingTermLeaves").textContent = `${el.remaining_term_leaves} / ${el.max_term_leaves}`;
    document.getElementById("spNextLeavePct").textContent = `${el.next_leave_pct}% (-${el.next_leave_drop}%)`;
    document.getElementById("spFeeStatus").textContent = `${fees.current_month_status} (Sem: ${fees.semester_status})`;

    const htBtn = document.getElementById("spHallTicketBtn");
    if (htBtn) {
      if (ht.eligible) {
        htBtn.className = "btn btn-success";
        htBtn.textContent = "Download Hall Ticket (PDF)";
      } else {
        htBtn.className = "btn btn-danger";
        htBtn.textContent = "Hall Ticket Locked";
      }
    }

    // Populate Subject-Wise 75% Leave Breakdown
    const subjBody = document.getElementById("spSubjectEligibilityBody");
    if (subjBody) {
      subjBody.innerHTML = (data.subjects || [])
        .map(
          (s) => `
        <tr>
          <td><strong>${s.course_code}</strong></td>
          <td>${s.course_name}</td>
          <td>${s.present} / ${s.total}</td>
          <td>${s.absent}</td>
          <td><strong>${s.percentage}%</strong></td>
          <td>${s.eligible ? `${s.safe_leaves} safe leaves` : `Need ${s.recovery_classes} classes`}</td>
          <td><span class="badge ${s.eligible ? "badge-open" : "badge-closed"}">${s.eligible ? "ELIGIBLE" : "SHORTAGE"}</span></td>
        </tr>`
        )
        .join("");
    }

    const badge = document.getElementById("spBadge");
    const banner = document.getElementById("spDecisionBanner");

    if (el.status === "SHORTAGE") {
      badge.textContent = `SHORTAGE (${el.percentage}%)`;
      badge.className = "badge badge-closed";
      banner.innerHTML = `
        <strong>🚨 Attendance Shortage (${el.percentage}%):</strong> You have taken <b>${el.absent} leave(s)</b>.
        You have <b>0 safe leaves allowed</b>. You must attend the next <b>${el.recovery_classes} consecutive classes</b> to reach 75%.
        Hall Ticket Status: <b>${ht.eligible ? "UNLOCKED" : "LOCKED (Clear Attendance/Fees/Assignments)"}</b>.
      `;
    } else if (el.status === "BORDERLINE") {
      badge.textContent = "EXACT 75.0% • BORDERLINE";
      badge.className = "badge badge-neutral";
      banner.innerHTML = `
        <strong>⚠️ Borderline (75.0%):</strong> <b>0 safe leaves left right now.</b>
        If you take 1 leave next, your attendance will drop by <b>${el.next_leave_drop}%</b> to <b>${el.next_leave_pct}%</b> (ineligible).
      `;
    } else {
      badge.textContent = `ELIGIBLE (${el.percentage}%)`;
      badge.className = "badge badge-open";
      banner.innerHTML = `
        <strong>✅ Good Standing (${el.percentage}%):</strong> Out of <b>${el.planned_working_days} department working days</b>,
        you have taken <b>${el.absent} leave(s)</b> and still have <b>${el.remaining_term_leaves} term leaves</b> in your 75% budget
        (<b>${el.safe_leaves} safe leave(s)</b> immediately available right now).
        Exam Hall Ticket: <b>${ht.eligible ? "READY TO DOWNLOAD" : "LOCKED (Check Fees / Overdue Assignments)"}</b>.
      `;
    }
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function loadCourses() {
  try {
    const res = await fetch(`${API_BASE}/api/courses`, { headers: authHeaders() });
    if (!res.ok) return;
    const courses = await res.json();

    const tbody = document.getElementById("coursesTableBody");
    const attSelect = document.getElementById("attCourseSelect");
    const marksSelect = document.getElementById("marksCourseSelect");
    const assignSelect = document.getElementById("assignCourseSelect");
    const noteSelect = document.getElementById("noteCourseSelect");

    tbody.innerHTML = "";
    attSelect.innerHTML = "";
    marksSelect.innerHTML = "";
    if (assignSelect) assignSelect.innerHTML = "";
    if (noteSelect) noteSelect.innerHTML = "";

    courses.forEach((c) => {
      tbody.innerHTML += `
        <tr>
          <td>${c.course_code}</td>
          <td>${c.course_name}</td>
          <td>Sem ${c.semester}</td>
          <td>${c.teacher_name || "-"}</td>
        </tr>`;
      const opt = `<option value="${c.course_id}">${c.course_code} - ${c.course_name} (Sem ${c.semester})</option>`;
      attSelect.innerHTML += opt;
      marksSelect.innerHTML += opt;
      if (assignSelect) assignSelect.innerHTML += opt;
      if (noteSelect) noteSelect.innerHTML += opt;
    });

    if (courses.length > 0) {
      loadMarkStats();
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadStudents() {
  const search = document.getElementById("studentSearchInput")?.value.trim() || "";
  const url = search
    ? `${API_BASE}/api/students?search=${encodeURIComponent(search)}`
    : `${API_BASE}/api/students`;
  try {
    const res = await fetch(url, { headers: authHeaders() });
    if (!res.ok) return;
    const students = await res.json();

    const tbody = document.getElementById("studentsTableBody");
    const enrollSel = document.getElementById("enrollStudentSelect");
    const overrideSel = document.getElementById("overrideStudentSelect");
    const marksSel = document.getElementById("marksStudentSelect");

    tbody.innerHTML = "";
    enrollSel.innerHTML = "";
    overrideSel.innerHTML = "";
    marksSel.innerHTML = "";

    students.forEach((s) => {
      const feePaid = s.current_month_status === "PAID" || s.semester_status === "PAID";
      const hasPhoto = s.enrolled_angles > 0;
      const idBtn = hasPhoto
        ? `<a href="/api/frontdesk/id-card/${encodeURIComponent(s.roll_no)}" target="_blank" class="btn btn-success btn-sm">Live-Photo ID</a>`
        : `<span class="muted">Capture Live Photo First</span>`;

      tbody.innerHTML += `
        <tr>
          <td><strong>${s.roll_no}</strong></td>
          <td>${s.full_name}</td>
          <td>${s.dept_code} - Sem ${s.semester}</td>
          <td><span class="badge ${feePaid ? "badge-open" : "badge-closed"}">${feePaid ? "PAID" : "UNPAID"}</span></td>
          <td><span class="badge ${hasPhoto ? "badge-open" : "badge-closed"}">${s.enrolled_angles} / 3</span></td>
          <td>
            <div class="btn-row" style="margin-top:0;">
              ${idBtn}
              <button class="btn btn-danger btn-sm" onclick="deleteStudent(${s.student_id})">Delete</button>
            </div>
          </td>
        </tr>`;
      const opt = `<option value="${s.student_id}">${s.roll_no} - ${s.full_name}</option>`;
      enrollSel.innerHTML += opt;
      overrideSel.innerHTML += opt;
      marksSel.innerHTML += opt;
    });
  } catch (err) {
    console.error(err);
  }
}

async function deleteStudent(studentId) {
  if (!confirm("Delete this student and all associated face templates?")) return;
  try {
    const res = await fetch(`${API_BASE}/api/students/${studentId}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (res.ok) {
      showMessage("globalToast", "Student deleted.", false);
      loadStudents();
      loadFeesTable();
    }
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function captureAndEnrollFace() {
  const studentId = parseInt(document.getElementById("enrollStudentSelect").value, 10);
  const angleType = document.getElementById("enrollAngleSelect").value;
  const imgB64 = grabFrameBase64("enrollVideo", "enrollCanvas");
  if (!studentId || !imgB64) {
    showMessage("globalToast", "Click 'Start Camera' first and wait for live video.", true);
    return;
  }

  try {
    const res = await fetch(`${API_BASE}/api/students/enroll-face`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        student_id: studentId,
        angle_type: angleType,
        image_base64: imgB64,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Enrollment failed");
    showMessage("globalToast", `${data.message} Live-Photo PDF ID Card is now unlocked!`, false);
    loadStudents();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

// ----------------------------------------------------------------------------
// High-Speed Hour-Wise Live Attendance (3 Compact Frames in 0.36s)
// ----------------------------------------------------------------------------
async function openAttendanceSession() {
  const courseId = parseInt(document.getElementById("attCourseSelect").value, 10);
  const hourSlot = parseInt(document.getElementById("attHourSelect").value, 10);
  if (!courseId) {
    showMessage("globalToast", "Create/select a course first.", true);
    return;
  }

  try {
    const res = await fetch(`${API_BASE}/api/attendance/sessions/open`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ course_id: courseId, hour_slot: hourSlot }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not open session");

    activeSessionId = data.session.session_id;
    lockManualOverride();
    const badge = document.getElementById("sessionStatusBadge");
    badge.textContent = `Session #${activeSessionId} • Hour ${hourSlot} (${data.session.status})`;
    badge.className = `badge ${data.session.status === "OPEN" ? "badge-open" : "badge-closed"}`;
    showMessage("globalToast", data.message, false);
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function scanFaceAttendance() {
  if (!activeSessionId) {
    showMessage("globalToast", "Open an hour session before scanning.", true);
    return;
  }

  const scanBtn = document.getElementById("scanBtn");
  scanBtn.disabled = true;
  scanBtn.textContent = "Scanning (0.4s)...";

  try {
    const frames = [];
    for (let i = 0; i < 3; i++) {
      const f = grabFrameBase64("attVideo", "attCanvas");
      if (f) frames.push(f);
      if (i < 2) await new Promise((r) => setTimeout(r, 120));
    }

    if (frames.length < 2) {
      throw new Error("Start the webcam first before scanning.");
    }

    const res = await fetch(`${API_BASE}/api/attendance/scan`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ session_id: activeSessionId, frames_base64: frames }),
    });
    const data = await res.json();
    if (!res.ok) {
      unlockManualOverride(data.detail || "Face not recognized");
      throw new Error(`${data.detail || "Scan failed"} — Manual fallback is now unlocked.`);
    }

    lockManualOverride();
    const box = document.getElementById("scanResultCard");
    box.innerHTML = `
      <strong>Verified Present (Live Face):</strong> ${data.full_name} (${data.roll_no})<br/>
      <span class="muted">Similarity: ${data.similarity_score} | Blink Verified: ${data.liveness.blink_detected ? "Yes" : "Motion"}</span>
    `;
    box.classList.remove("hidden");
    showMessage("globalToast", data.message, false);
    loadAttendanceReport();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  } finally {
    scanBtn.disabled = false;
    scanBtn.textContent = "Scan & Mark Present";
  }
}

async function applyManualOverride() {
  if (!liveScanFailedInSession) {
    showMessage("globalToast", "Manual override is locked. Attempt Live Face Scan first.", true);
    return;
  }
  if (!activeSessionId) {
    showMessage("globalToast", "Open an hour session first.", true);
    return;
  }
  const studentId = parseInt(document.getElementById("overrideStudentSelect").value, 10);
  const status = document.getElementById("overrideStatusSelect").value;

  try {
    const res = await fetch(`${API_BASE}/api/attendance/override`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        session_id: activeSessionId,
        student_id: studentId,
        status,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Override failed");
    showMessage("globalToast", `${data.message} (Manual fallback re-locked for next scan)`, false);
    lockManualOverride();
    loadAttendanceReport();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function closeAttendanceSession() {
  if (!activeSessionId) {
    showMessage("globalToast", "No active session selected.", true);
    return;
  }

  try {
    const res = await fetch(`${API_BASE}/api/attendance/sessions/${activeSessionId}/close`, {
      method: "POST",
      headers: authHeaders(),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not close session");

    lockManualOverride();
    const badge = document.getElementById("sessionStatusBadge");
    badge.textContent = `Session #${activeSessionId} (CLOSED)`;
    badge.className = "badge badge-closed";

    const list = document.getElementById("absenteeAlertsList");
    list.innerHTML = "";
    if (data.whatsapp_alerts.length === 0) {
      list.innerHTML = `<p class="muted">All students in this class were present! Zero absentees.</p>`;
    } else {
      data.whatsapp_alerts.forEach((a) => {
        list.innerHTML += `
          <div class="alert-row">
            <span><strong>${a.roll_no}</strong> - ${a.full_name}</span>
            <a href="${a.whatsapp_url}" target="_blank" class="btn btn-success btn-sm">Send WhatsApp Alert</a>
          </div>`;
      });
    }

    showMessage("globalToast", data.message, false);
    loadAttendanceReport();
    const user = getUser();
    if (user) loadRoleShortageAlerts(user.role);
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

// ----------------------------------------------------------------------------
// Marks & Reports
// ----------------------------------------------------------------------------
async function loadMarkStats() {
  const courseId = document.getElementById("marksCourseSelect")?.value;
  const examType = document.getElementById("marksExamType")?.value || "INTERNAL_1";
  if (!courseId) return;

  try {
    const res = await fetch(`${API_BASE}/api/marks/stats/${courseId}?exam_type=${examType}`, {
      headers: authHeaders(),
    });
    if (!res.ok) return;
    const stats = await res.json();

    document.getElementById("statAvg").textContent = stats.average;
    document.getElementById("statHigh").textContent = stats.highest;
    document.getElementById("statLow").textContent = stats.lowest;
    document.getElementById("statPass").textContent = `${stats.pass_rate}%`;

    const tbody = document.getElementById("marksTableBody");
    tbody.innerHTML = "";
    stats.records.forEach((r) => {
      tbody.innerHTML += `
        <tr>
          <td>${r.roll_no}</td>
          <td>${r.full_name}</td>
          <td>${r.marks_obtained} / ${r.max_marks}</td>
        </tr>`;
    });
  } catch (err) {
    console.error(err);
  }
}

async function loadAttendanceReport() {
  try {
    const res = await fetch(`${API_BASE}/api/reports/attendance-summary`, {
      headers: authHeaders(),
    });
    if (!res.ok) return;
    const data = await res.json();

    const tbody = document.getElementById("reportTableBody");
    tbody.innerHTML = "";
    data.students.forEach((st) => {
      const alertBtn = st.whatsapp_alert_url
        ? `<a href="${st.whatsapp_alert_url}" target="_blank" class="btn btn-danger btn-sm">Notify Parent</a>`
        : `<span class="muted">Eligible</span>`;
      tbody.innerHTML += `
        <tr>
          <td><strong>${st.roll_no}</strong></td>
          <td>${st.full_name}</td>
          <td>${st.attended_hours} / ${st.total_hours}</td>
          <td><strong>${st.percentage}%</strong></td>
          <td>${st.safe_leaves} now (${st.remaining_term_leaves}/${st.planned_working_days}d)</td>
          <td>${st.next_leave_pct}% (-${st.next_leave_drop}%)</td>
          <td><span class="badge ${st.below_threshold ? "badge-closed" : "badge-open"}">${st.below_threshold ? "SHORTAGE (<75%)" : "ELIGIBLE"}</span></td>
          <td>${alertBtn}</td>
        </tr>`;
    });
  } catch (err) {
    console.error(err);
  }
}

async function loadRoleShortageAlerts(role) {
  try {
    const res = await fetch(`${API_BASE}/api/alerts/${encodeURIComponent(role)}`, {
      headers: authHeaders(),
    });
    if (!res.ok) return;
    const data = await res.json();

    const feed = document.getElementById("roleShortageAlertsFeed");
    const spList = document.getElementById("spAlertsList");
    const html = data.alerts.length === 0
      ? `<p class="muted">No &lt;75% attendance shortage alerts for ${role}.</p>`
      : data.alerts.map((a) => `
          <div class="alert-row">
            <span><strong>[${a.dept_code}]</strong> ${a.message}</span>
            ${a.whatsapp_url ? `<a href="${a.whatsapp_url}" target="_blank" class="btn btn-danger btn-sm">WhatsApp Parent</a>` : ""}
          </div>
        `).join("");

    if (feed) feed.innerHTML = html;
    if (spList) spList.innerHTML = html;
  } catch (err) {
    console.error(err);
  }
}

async function downloadCsvReport() {
  try {
    const res = await fetch(`${API_BASE}/api/reports/export-csv`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error("Failed to download CSV");
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "smart_campus_attendance_report.csv";
    a.click();
    window.URL.revokeObjectURL(url);
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

// ----------------------------------------------------------------------------
// Principal / HOD Governance & Department Working Days
// ----------------------------------------------------------------------------
async function loadDeptWorkingDays() {
  const container = document.getElementById("deptWorkingDaysList");
  if (!container) return;
  try {
    const res = await fetch(`${API_BASE}/api/department/working-days`, { headers: authHeaders() });
    if (!res.ok) return;
    const rows = await res.json();
    container.innerHTML = rows.map((d) => `
      <div class="alert-row">
        <span><strong>${d.dept_code}</strong> (${d.dept_name}) — Working Days: <strong>${d.total_working_days}</strong></span>
        <span class="muted">Updated by: ${d.updated_by}</span>
      </div>
    `).join("");
  } catch (err) {
    console.error(err);
  }
}

async function saveDeptWorkingDays() {
  const dept_code = document.getElementById("deptConfigCode").value.trim().toUpperCase();
  const total_working_days = parseInt(document.getElementById("deptConfigDays").value, 10);
  if (!dept_code || !total_working_days) {
    showMessage("globalToast", "Enter department code and working days.", true);
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/api/department/working-days`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ dept_code, total_working_days }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save working days");
    showMessage("globalToast", data.message, false);
    loadDeptWorkingDays();
    loadAttendanceReport();
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}

async function loadSettings() {
  try {
    const res = await fetch(`${API_BASE}/api/settings`, { headers: authHeaders() });
    if (!res.ok) return;
    const settings = await res.json();

    const container = document.getElementById("settingsContainer");
    container.innerHTML = "";
    settings.forEach((s) => {
      container.innerHTML += `
        <div class="setting-item">
          <div>
            <strong>${s.setting_key}</strong>
            <div class="muted">Last updated: ${s.updated_at}</div>
          </div>
          <div class="btn-row" style="margin-top:0;">
            <input type="text" id="set_${s.setting_key}" value="${s.setting_value}" style="width:120px;" />
            <button class="btn btn-primary btn-sm" onclick="saveSetting('${s.setting_key}')">Update</button>
          </div>
        </div>`;
    });
  } catch (err) {
    console.error(err);
  }
}

async function saveSetting(key) {
  const val = document.getElementById(`set_${key}`).value.trim();
  try {
    const res = await fetch(`${API_BASE}/api/settings`, {
      method: "PUT",
      headers: authHeaders(),
      body: JSON.stringify({ setting_key: key, setting_value: val }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to update setting");
    showMessage("globalToast", `Updated ${key} = ${val}`, false);
  } catch (err) {
    showMessage("globalToast", err.message, true);
  }
}
