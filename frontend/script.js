// 1. Render Student 75% Leave Eligibility Card
function updateLeaveEligibilityUI(totalClasses, presentClasses) {
  const absent = Math.max(0, totalClasses - presentClasses);
  const pct = totalClasses > 0 ? Number(((presentClasses / totalClasses) * 100).toFixed(2)) : 100;

  document.getElementById("eligTotal").innerText = totalClasses;
  document.getElementById("eligPresent").innerText = presentClasses;
  document.getElementById("eligAbsent").innerText = absent;
  document.getElementById("eligPct").innerText = pct + "%";

  const badge = document.getElementById("eligBadge");
  const box = document.getElementById("eligDecisionText");

  if (totalClasses === 0) {
    badge.innerText = "NO CLASSES";
    badge.style.background = "#475569";
    box.style.background = "#1e293b";
    box.innerText = "No classes recorded yet.";
    return;
  }

  if (pct > 75.0) {
    const safeLeaves = Math.floor((presentClasses / 0.75) - totalClasses);
    badge.innerText = "GOOD • ELIGIBLE";
    badge.style.background = "#16a34a";
    box.style.background = "rgba(22,163,74,0.18)";
    box.style.border = "1px solid #16a34a";
    box.innerHTML = safeLeaves > 0
      ? `✅ Good standing (${pct}%). You can safely take <b>${safeLeaves} more leave(s)</b> and still stay at or above 75%.`
      : `✅ Eligible (${pct}%), but <b>0 safe leaves left</b>—taking even 1 leave drops you below 75%.`;
  } else if (pct === 75.0) {
    badge.innerText = "EXACT 75% • BORDERLINE";
    badge.style.background = "#d97706";
    box.style.background = "rgba(217,119,6,0.18)";
    box.style.border = "1px solid #d97706";
    box.innerHTML = `⚠️ Exact 75.0%. <b>0 leaves allowed.</b> Missing the next class will make you ineligible for exams.`;
  } else {
    const needed = Math.ceil((0.75 * totalClasses - presentClasses) / 0.25);
    badge.innerText = "SHORTAGE (<75%)";
    badge.style.background = "#dc2626";
    box.style.background = "rgba(220,38,38,0.18)";
    box.style.border = "1px solid #dc2626";
    box.innerHTML = `🚨 Attendance Shortage (${pct}%). <b>0 leaves allowed.</b> Attend the next <b>${needed} consecutive classes</b> to reach 75%.`;
  }
}

// 2. Front Desk Enrollment & PDF ID Download
async function submitFrontDeskEnrollment() {
  const payload = {
    full_name: document.getElementById("fdFullName").value,
    department: document.getElementById("fdDepartment").value,
    semester: document.getElementById("fdSemester").value,
    parent_phone: document.getElementById("fdParentPhone").value,
    password: document.getElementById("fdPassword").value
  };

  const res = await fetch("/api/frontdesk/enroll", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) {
    alert(data.detail || "Enrollment failed");
    return;
  }

  document.getElementById("fdEnrollResult").innerHTML = `
    <div style="background:#1e293b; border:1px solid #22c55e; padding:12px; border-radius:8px;">
      <div>✅ <b>Enrolled Successfully!</b></div>
      <div>Permanent Unique ID (Locked): <input type="text" value="${data.unique_id}" readonly style="background:#0f172a; color:#38bdf8; border:1px solid #334155; padding:4px 8px; border-radius:4px; font-weight:700;"></div>
      <div>Department Dataset: <b>${data.department}</b> | Student Login: <b>${data.student_username}</b> | Parent Login: <b>${data.parent_username}</b></div>
      <div style="margin-top:8px;">
        <a href="${data.id_card_pdf_url}" target="_blank" style="display:inline-block; background:#16a34a; color:#fff; padding:8px 14px; border-radius:6px; text-decoration:none; font-weight:700;">
          Download PDF College ID Card
        </a>
      </div>
    </div>
  `;
}