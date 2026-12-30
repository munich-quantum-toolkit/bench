// Copyright (c) 2023 - 2026 Chair for Design Automation, TUM
// Copyright (c) 2025 - 2026 Munich Quantum Software Company GmbH
// All rights reserved.
//
// SPDX-License-Identifier: MIT
//
// Licensed under the MIT License

const filter = document.querySelector("#catalogue-filter");
const search = filter.querySelector("input");
const rows = document.querySelectorAll(".tag_catalogue tbody tr");

function filterBenchmarks() {
  const query = search.value.trim().toLowerCase();
  let matches = 0;
  for (const row of rows) {
    row.hidden = !row.textContent.toLowerCase().includes(query);
    if (!row.hidden) matches++;
  }
  filter.querySelector("output").value = `${matches} of ${rows.length}`;
}

if (rows.length) {
  filter.hidden = false;
  search.addEventListener("input", filterBenchmarks);
  filterBenchmarks();
}
