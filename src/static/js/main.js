/* RetroBridge v0.9.0 — Application Bootstrap */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
(async function bootstrapRetroBridge() {
  await loadI18n();
  applyTranslations();
  await loadState(false);
})();
