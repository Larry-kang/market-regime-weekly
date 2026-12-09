// Theme switch helpers (pure functions; DOM glue lives in theme.js). The registry comes from mkdocs.yml
// (extra.theme_switch) via window.MRW_THEME, so adding a theme never touches this file.
export function themeIds(registry) {
  return registry.themes.map(theme => theme.id);
}

export function normalizeTheme(value, registry) {
  return themeIds(registry).includes(value) ? value : registry.default;
}

export function loadTheme(storage, registry) {
  try {
    return normalizeTheme(storage && storage.getItem(registry.key), registry);
  } catch {
    return registry.default;
  }
}

export function saveTheme(storage, id, registry) {
  const value = normalizeTheme(id, registry);
  try {
    storage.setItem(registry.key, value);
  } catch {
    // Private mode or blocked storage: the choice still applies for this page view.
  }
  return value;
}

export function applyTheme(root, id, registry) {
  const value = normalizeTheme(id, registry);
  root.setAttribute("data-theme", value);
  return value;
}

export function switchModel(registry, current) {
  const active = normalizeTheme(current, registry);
  return registry.themes.map(theme => ({id: theme.id, label: theme.label, pressed: theme.id === active}));
}
