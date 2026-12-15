(() => {
  "use strict";
  const {t,en,locale} = window.SpecI18n;
  const levels = en ? ["0 steps","1 step","2–3 steps","4–5 steps","6–11 steps","12 or more steps"]
    : ["0 步","1 步","2–3 步","4–5 步","6–11 步","12 步及以上"];
  const formatDay = new Intl.DateTimeFormat(locale, {month:"numeric", day:"numeric", weekday:"short"});
  const clock = hour => String(hour).padStart(2, "0") + ":00";
  const dayKey = date => [date.getFullYear(), date.getMonth(), date.getDate()].join("-");
  function mount(element, activity, route, routeLabel) {
    if (!element) return;
    if (!Array.isArray(activity)) {
      element.innerHTML = `<div class="activity-head"><h2>${t("Routing activity","调度热力图")}</h2><p class="heat-meta">${t("Step counts by time are unavailable.","暂时读不到各时段的步骤数。")}</p></div>`;
      return;
    }
    const now = new Date();
    const days = Array.from({length:7}, (_, n) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + n - 6));
    const counts = days.map(() => Array(12).fill(0));
    const dayIndices = new Map(days.map((day,i) => [dayKey(day), i]));
    for (const item of activity) {
      const time = new Date(item.hour);
      const row = dayIndices.get(dayKey(time));
      if (row !== undefined && (route === "all" || item.route === route) && Number.isInteger(item.steps)) {
        counts[row][Math.floor(time.getHours() / 2)] += item.steps;
      }
    }
    const notYet = (row, col) => row === 6 && col * 2 > now.getHours();
    const description = (r,c) => {
      const count=counts[r][c];
      const status=notYet(r,c)?t("Not started yet","还没到这个时段"):t(`${count} ${count===1?"step":"steps"}`,`${count} 步`);
      return formatDay.format(days[r])+" "+clock(c*2)+"–"+clock(c*2+2)+" · "+status;
    };
    let selected = 72 + Math.floor(now.getHours()/2);
    let peak = 0;
    const gridRows = counts.map((row,r) => {
      const cells = row.map((value,c) => {
        if (value > peak) { selected = r * 12 + c; peak = value; }
        const shade = [0, 1, 3, 5, 11, Infinity].findIndex(n => value <= n);
        const idx = r * 12 + c;
        return '<span role="gridcell" id="heat-cell-' + idx + '" data-cell="' + idx + '" class="heat-cell ' + (notYet(r,c) ? 'heat-out' : 'heat-'+shade) + '" aria-label="' + description(r,c) + '"></span>';
      }).join("");
      const weekday = days[r].toLocaleDateString(locale,{weekday:"short"});
      return '<div class="heat-row" role="row"><span class="heat-day" role="rowheader" title="' + formatDay.format(days[r]) + '">' + weekday + '</span>' + cells + '</div>';
    }).join("");
    const legend = levels.map((label,i) => '<i class="heat-swatch heat-' + i + '" title="' + label + '"></i>').join("");
    element.innerHTML = `<header class="activity-head"><div class="heat-title"><h2 id="heat-heading">${t("Routing activity","调度热力图")}</h2><span class="heat-scope">${route === "all" ? "" : routeLabel}</span></div>
      <div class="heat-meta"><span>${t("Last 7 days · local time","近 7 天 · 本地时间")}</span><span class="heat-scale" aria-label="${t("Color shows the number of steps","颜色代表步骤数")}"><span>0</span><span class="heat-ramp">${legend}</span><span>${t("12+ steps","12+ 步")}</span></span></div></header>
      <span class="sr-only" id="heat-hint">${t("Use the arrow keys to see the step count for each time slot.","按方向键查看不同时段的步骤数。")}</span>
      <div class="heat-grid" role="grid" tabindex="0" aria-label="${t("Routing steps per two-hour period","每两小时的调度步骤数")}" aria-describedby="heat-hint">${gridRows}</div>
      <div class="heat-axis" aria-hidden="true"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div><div class="heat-foot"><output class="heat-reading"></output></div>`;
    const grid = element.querySelector(".heat-grid");
    const reading = element.querySelector(".heat-reading");
    const squares = grid.querySelectorAll("[data-cell]");
    function select(index) {
      squares[selected].classList.remove("heat-selected");
      selected = index;
      squares[index].classList.add("heat-selected");
      grid.setAttribute("aria-activedescendant", squares[index].id);
      reading.textContent = squares[index].getAttribute("aria-label");
    }
    select(selected);
    function point(event) {
      const cell = event.target.closest("[data-cell]");
      if (cell) select(Number(cell.dataset.cell));
    }
    grid.addEventListener("pointerover", point);
    grid.addEventListener("click", point);
    grid.addEventListener("keydown", event => {
      const row = Math.floor(selected / 12), col = selected % 12;
      let index;
      switch (event.key) {
        case "ArrowLeft": index = row * 12 + Math.max(0,col-1); break;
        case "ArrowRight": index = row * 12 + Math.min(11,col+1); break;
        case "ArrowUp": index = Math.max(0,row-1)*12 + col; break;
        case "ArrowDown": index = Math.min(6,row+1)*12 + col; break;
        case "Home": index = event.ctrlKey ? 0 : row*12; break;
        case "End": index = event.ctrlKey ? 83 : row*12+11; break;
        default: return;
      }
      event.preventDefault();
      select(index);
    });
  }
  window.SpecActivity = Object.freeze({mount});
})();
