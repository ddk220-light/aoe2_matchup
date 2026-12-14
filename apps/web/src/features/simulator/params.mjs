export function readSimParams(search) {
    const q = new URLSearchParams(search || "");
    const get = (k) => (q.has(k) ? q.get(k) : null);
    const pick = (...keys) => {
      for (const k of keys) {
        const val = get(k);
        if (val !== null && val !== "") return val;
      }
      return null;
    };
    // Compatibility with the already-published Varangian Guard video links
    // and legacy /vs/ landing links (?a_civ=...&a_unit=...&b_civ=...&b_unit=...).
    const unit = (side) => {
      const civ = side === 1 ? pick("civ1", "a_civ") : pick("civ2", "b_civ");
      const raw = side === 1 ? pick("unit1", "a_unit") : pick("unit2", "b_unit");
      return civ === "Varangians" && raw === "elite_varangian_guard_varangians"
        ? "elite_varangian_guard" : raw;
    };
    return {
      civ1: pick("civ1", "a_civ"), unit1: unit(1),
      civ2: pick("civ2", "b_civ"), unit2: unit(2),
      age1: get("age1"), age2: get("age2"),
      mode: get("mode"),
      resources: get("resources"),
      resources1: get("resources1"), resources2: get("resources2"),
      count1: get("count1"), count2: get("count2"),
      relics1: get("relics1"), relics2: get("relics2"),
      kills1: get("kills1"), kills2: get("kills2"),
      autorun: q.get("autorun") === "1",
    };
  }
