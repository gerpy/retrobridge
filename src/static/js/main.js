/* RetroBridge v0.9.0 — Application Bootstrap */
(async function bootstrapRetroBridge() {
  await loadI18n();
  applyTranslations();
  await loadState(false);
})();
