(function () {
  const form = document.getElementById("workout-log-form");
  const rows = document.getElementById("workout-log-rows");
  const template = document.getElementById("workout-log-empty-row");
  const addButton = document.getElementById("add-workout-log-row");

  if (!form || !rows || !template || !addButton) {
    return;
  }

  const totalForms = form.querySelector('input[name$="-TOTAL_FORMS"]');
  if (!totalForms) {
    return;
  }

  addButton.addEventListener("click", function () {
    const index = parseInt(totalForms.value, 10) || 0;
    const markup = template.innerHTML.split("__prefix__").join(index);
    rows.insertAdjacentHTML("beforeend", markup);
    totalForms.value = index + 1;

    const newRow = rows.lastElementChild;
    const firstInput = newRow && newRow.querySelector("select, input");
    if (firstInput) {
      firstInput.focus();
    }
  });

  rows.addEventListener("click", function (event) {
    const button = event.target.closest("[data-remove-row]");
    if (!button) {
      return;
    }
    const row = button.closest(".workout-log-row");
    if (row) {
      row.remove();
    }
  });
})();
