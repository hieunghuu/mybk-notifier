// Runs in <head>, before the first paint, so a saved dark theme does not flash white.
try { const theme = localStorage.getItem('theme'); if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme; } catch {}
