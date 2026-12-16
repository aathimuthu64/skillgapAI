document.addEventListener("DOMContentLoaded", function () {
  // Auto-dismiss transient alerts after 6 seconds
  document.querySelectorAll(".alert.auto-dismiss").forEach(function (el) {
    setTimeout(function () {
      if (window.bootstrap && bootstrap.Alert) {
        bootstrap.Alert.getOrCreateInstance(el).close();
      }
    }, 6000);
  });
});

// Helper to populate Edit Private Job Modal in Admin
function fillPrivateJobModal(btn) {
  const form = document.getElementById("privateJobForm");
  if (!form) return;
  form.querySelector('[name="action"]').value = "edit";
  form.querySelector('[name="job_id"]').value = btn.dataset.id;
  form.querySelector('[name="title"]').value = btn.dataset.title;
  form.querySelector('[name="company_id"]').value = btn.dataset.companyId;
  form.querySelector('[name="category"]').value = btn.dataset.category;
  form.querySelector('[name="required_qualification"]').value = btn.dataset.qualification;
  form.querySelector('[name="required_languages"]').value = btn.dataset.languages;
  form.querySelector('[name="required_experience_years"]').value = btn.dataset.exp;
  form.querySelector('[name="salary_display"]').value = btn.dataset.salary;
  form.querySelector('[name="location"]').value = btn.dataset.location;
  form.querySelector('[name="job_type"]').value = btn.dataset.jobType;
  form.querySelector('[name="vacancy_status"]').value = btn.dataset.status;
  form.querySelector('[name="application_url"]').value = btn.dataset.appUrl;
  form.querySelector('[name="source_url"]').value = btn.dataset.srcUrl;
  form.querySelector('[name="description"]').value = btn.dataset.description;
  const titleEl = document.getElementById("privateJobModalTitle");
  if (titleEl) titleEl.textContent = "Edit Private Job";
}

function resetPrivateJobModal() {
  const form = document.getElementById("privateJobForm");
  if (!form) return;
  form.reset();
  form.querySelector('[name="action"]').value = "add";
  form.querySelector('[name="job_id"]').value = "";
  const titleEl = document.getElementById("privateJobModalTitle");
  if (titleEl) titleEl.textContent = "Add New Private Job";
}
