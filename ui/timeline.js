// Lays out one week of classes: only the hours that are used, with long empty stretches folded into one row.
(() => {
  const LONGEST_OPEN_GAP = 3, ROWS_PER_HOUR = 2;
  const minutes = time => +time.slice(0, 2) * 60 + +time.slice(3, 5);

  // Returns the grid rows. Line 1 is the day header, so hours start at line 2.
  globalThis.weekTimeline = classes => {
    const spans = classes.map(c => [Math.floor(minutes(c.start) / 60), Math.ceil(minutes(c.end) / 60)]);
    const first = Math.min(...spans.map(s => s[0])), last = Math.max(...spans.map(s => s[1]));
    const isUsed = hour => spans.some(([from, to]) => from <= hour && hour < to);
    const lineOf = {}, hours = [], gaps = [];
    let line = 2;
    for (let hour = first; hour < last;) {
      let end = hour;
      while (end < last && !isUsed(end)) end++;
      if (end - hour > LONGEST_OPEN_GAP) {
        gaps.push({ from: hour, to: end, line });
        for (; hour < end; hour++) lineOf[hour] = line;
        line += 1;
      } else {
        lineOf[hour] = line;
        hours.push({ hour, line });
        line += ROWS_PER_HOUR;
        hour++;
      }
    }
    lineOf[last] = line;
    const row = time => lineOf[Math.floor(minutes(time) / 60)] + Math.round(minutes(time) % 60 / (60 / ROWS_PER_HOUR));
    return { rowCount: line - 2, hours, gaps, row };
  };
})();
