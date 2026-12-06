(() => {
  const form = document.querySelector(".bet-form");
  if (!form) return;

  const game = form.dataset.game;
  const spinButton = form.querySelector(".spin-button");
  form.addEventListener("submit", (event) => {
    if (form.dataset.submitting === "true") {
      event.preventDefault();
      return;
    }
    form.dataset.submitting = "true";
    spinButton.classList.add("is-spinning");
    spinButton.disabled = true;
    spinButton.setAttribute("aria-busy", "true");
    spinButton.textContent = "Procesando resultado…";
  });

  if (game !== "roulette") return;
  const optionsNode = document.getElementById("roulette-selection-options");
  const betType = document.getElementById("id_bet_type");
  const selection = document.getElementById("id_selection");
  if (!optionsNode || !betType || !selection) return;
  const options = JSON.parse(optionsNode.textContent);

  const refreshSelection = () => {
    const values = options[betType.value] || [];
    const previous = selection.value;
    selection.replaceChildren(...values.map(([value, label]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      return option;
    }));
    if (values.some(([value]) => value === previous)) selection.value = previous;
    if (betType.value === "number") {
      selection.setAttribute("aria-label", "Número de ruleta, del cero al treinta y seis");
    }
  };
  betType.addEventListener("change", refreshSelection);
  refreshSelection();
})();
