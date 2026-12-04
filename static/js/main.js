document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("img[data-fallback]").forEach((image) => {
    image.addEventListener("error", () => {
      if (image.dataset.fallbackApplied) return;
      image.dataset.fallbackApplied = "true";
      image.src = image.dataset.fallback;
    });
  });

  const reservationForm = document.getElementById("reserveForm");
  if (reservationForm) {
    const start = reservationForm.querySelector("#start_date");
    const end = reservationForm.querySelector("#end_date");
    const summary = reservationForm.querySelector("#priceCalculation");
    const daysLabel = reservationForm.querySelector("#days");
    const totalLabel = reservationForm.querySelector("#totalPrice");
    const dailyRate = Number(reservationForm.dataset.dailyRate);
    const today = new Date();
    const todayValue = new Date(today.getTime() - today.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 10);

    start.min = todayValue;
    end.min = todayValue;

    const updateEstimate = () => {
      end.min = start.value || todayValue;
      if (!start.value || !end.value) {
        summary.classList.add("d-none");
        return;
      }

      const startDate = new Date(start.value + "T00:00:00");
      const endDate = new Date(end.value + "T00:00:00");
      const numberOfDays = Math.round((endDate - startDate) / 86400000);
      if (numberOfDays < 1 || !Number.isFinite(dailyRate)) {
        summary.classList.add("d-none");
        return;
      }

      daysLabel.textContent = String(numberOfDays);
      totalLabel.textContent = (numberOfDays * dailyRate).toFixed(2);
      summary.classList.remove("d-none");
    };

    start.addEventListener("change", updateEstimate);
    end.addEventListener("change", updateEstimate);
  }

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  const revealItems = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries, currentObserver) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          currentObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    revealItems.forEach((item) => observer.observe(item));
  } else {
    revealItems.forEach((item) => item.classList.add("is-visible"));
  }
});
