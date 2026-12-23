(() => {
  const U = window.HCMUTInspector, { L, esc, Icon, Button } = U, $ = s => document.querySelector(s);
  // D is the last answer of /api/state. NOW follows the clock of that answer.
  let D = null, NOW = new Date(), DAY = 864e5;
  const p2 = n => String(n).padStart(2, '0');
  // English spells the month out: 05/01 could be read as 1 May.
  const en = () => S.lang === 'en', DOW = 'Sun Mon Tue Wed Thu Fri Sat'.split(' '), MON = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
  const dow = d => en() ? DOW[d.getDay()] : d.getDay() ? 'thứ ' + (d.getDay() + 1) : 'chủ nhật', dm = d => en() ? d.getDate() + ' ' + MON[d.getMonth()] : p2(d.getDate()) + '/' + p2(d.getMonth() + 1), hm = d => p2(d.getHours()) + ':' + p2(d.getMinutes());
  const cap = s => s[0].toUpperCase() + s.slice(1), midnight = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const daysTo = d => Math.round((midnight(d) - midnight(NOW)) / DAY);
  const rel = d => ({ '-1': L('Hôm qua'), 0: L('Hôm nay'), 1: L('Ngày mai') })[daysTo(d)];
  const dayName = d => rel(d) ? `${rel(d)}, ${dow(d)} ${dm(d)}` : cap(`${dow(d)} ${dm(d)}`);

  // Calendar export. Vietnam is UTC+7 all year.
  const local = s => s.replace(/[-:]/g, '') + '00', utc = s => new Date(s + ':00+07:00').toISOString().replace(/[-:]|\.000/g, '');
  const gcal = e => e && 'https://calendar.google.com/calendar/render?' + new URLSearchParams({ action: 'TEMPLATE', text: e.title, dates: local(e.start) + '/' + local(e.end || e.start), ctz: 'Asia/Ho_Chi_Minh', location: e.loc || '' });
  const icsText = s => s.replace(/([\\;,])/g, '\\$1');
  const ics = evs => ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//hcmut whisperer//' + S.lang.toUpperCase(), ...evs.flatMap((e, i) => ['BEGIN:VEVENT', `UID:${local(e.start)}-${i}@hcmut-whisperer`, 'DTSTAMP:' + utc(D.now), 'DTSTART:' + utc(e.start), ...(e.end ? ['DTEND:' + utc(e.end)] : []), 'SUMMARY:' + icsText(e.title), ...(e.loc ? ['LOCATION:' + icsText(e.loc)] : []), 'END:VEVENT']), 'END:VCALENDAR', ''].join('\r\n');
  function download(name, evs) {
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([ics(evs)], { type: 'text/calendar' })); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1e3); toast(L('Đã tải {name}', { name }));
  }

  const stored = () => { try { return localStorage.getItem('lang'); } catch { return ''; } };
  // view: loading, locked (opened without a valid link), off (app not running) or ready.
  const S = { lang: stored() === 'en' ? 'en' : 'vi', view: 'loading', updates: [], read: 'all', type: 'all', course: 'all', week: 0, tab: 'class' };
  const ROUTES = [['overview', () => L('Tổng quan'), 'house'], ['updates', () => L('Cập nhật'), 'bell'], ['schedule', () => L('Lịch'), 'calendar-days'], ['deadlines', () => L('Hạn nộp'), 'clipboard-list'], ['settings', () => L('Cài đặt'), 'settings']];
  const route = () => ROUTES.some(r => r[0] === location.hash.slice(1)) ? location.hash.slice(1) : 'overview';
  const RANK = ['exam', 'deadline', 'class', 'assignment', 'news', 'material', 'file'], rank = u => RANK.indexOf(u.type);
  const unread = () => S.updates.filter(u => !u.read), courses = () => [...new Map(S.updates.map(u => [u.code, u.course]))];

  const LANGS = [['vi', 'Tiếng Việt'], ['en', 'English']];
  const THEMES = [['auto', () => L('Theo máy')], ['light', () => L('Sáng')], ['dark', () => L('Tối')]];
  const theme = () => document.documentElement.dataset.theme || 'auto';
  function setTheme(value) {
    if (value === 'auto') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = value;
    try { localStorage.setItem('theme', value); } catch {}
  }
  const running = () => D.job.running, busy = () => running() === 'check';
  const setup = () => S.view === 'ready' && (!D.account || !D.settings.setup_done);
  const hasData = () => Object.values(D.sources).some(s => s.savedAt);
  const failed = () => Object.entries(D.sources).filter(([, s]) => s.state === 'down' || s.state === 'login');
  const sources = () => Object.entries(D.sources).map(([k, s]) => [k, busy() ? 'busy' : s.state === 'none' ? 'off' : s.state]);
  const checkedAt = () => { const t = Object.values(D.sources).map(s => s.savedAt).filter(Boolean).sort().pop(); return t ? cap(moment(t)) : L('Chưa check'); };
  const moment = s => { const t = new Date(s); return `${rel(t) || dow(t) + ' ' + dm(t)}, ${hm(t)}`; };
  function banners() {
    if (busy()) return '';
    return failed().map(([site, s]) => {
      const text = s.savedAt ? L('Đang xem dữ liệu lúc {when}.', { when: moment(s.savedAt).toLowerCase() }) : '';
      return s.state === 'login' ? U.Banner({ icon: 'log-in', title: L('{site}: hết phiên đăng nhập', { site }), text, action: { label: L('Đăng nhập'), act: 'login', kind: 'primary', disabled: !!running() } })
        : U.Banner({ lost: true, title: s.reason === 'unreachable' ? L('Mất kết nối {site}', { site }) : L('{site} trả về dữ liệu lạ', { site }), text, action: { label: L('Thử lại'), act: 'check' } });
    }).join('');
  }

  // The app's own words around names that come from the school. Built on every render, so a language change applies at once.
  const when = s => { const t = new Date(s), day = rel(t); return `${hm(t)} ${day ? day.toLowerCase() : dow(t) + ' ' + dm(t)}`; };
  const evDue = d => ({ title: L('Hạn nộp {name} ({code})', d), start: d.due });
  const evExam = e => e.start ? { title: L('Thi {term} {course} ({code})', { ...e, term: L(e.term).toLowerCase(), Term: L(e.term) }), start: e.start, end: e.end, loc: e.room || '' } : null;
  const nextDate = c => c?.dates.find(d => d >= D.now.slice(0, 10));
  const evClass = (c, d) => d ? { title: `${c.course} (${c.code})`, start: `${d}T${c.start}`, end: `${d}T${c.end}`, loc: c.room || '' } : null;
  const examTime = e => { if (!e.start) return e.date ? dayMonth(e.date) : L('Chưa có ngày'); const t = new Date(e.start); return `${dow(t)} ${dm(t)}, ${hm(t)}${e.end ? '–' + hm(new Date(e.end)) : ''}`; };
  const dayMonth = s => { const t = new Date(s + 'T00:00'); return `${dow(t)} ${dm(t)}`; };
  const weekday = n => en() ? DOW[n] : n ? 'thứ ' + (n + 1) : 'chủ nhật';
  const classTime = c => c.start ? `${weekday(c.dow)}, ${c.start}–${c.end}` : L('Chưa có giờ');
  // How a schedule entry changed: it can appear, disappear, move to another room or to another time.
  const changeOf = (u, time, words) => {
    const { old, new: now } = u, sameTime = old && now && time(old) === time(now);
    return { title: !old ? words.added : !now ? words.removed : sameTime && old.room !== now.room ? words.room : sameTime ? words.other : words.time,
      when: time(now || old), was: old && now && !sameTime ? time(old) : '', gone: !now, moved: !!old && !!now && old.room !== now.room, room: (now || old)?.room, from: old?.room, to: now?.room };
  };
  const say = u => {
    if (u.type === 'exam') {
      const c = changeOf(u, examTime, { added: L('Có lịch thi mới'), removed: L('Không còn trong lịch thi'), room: L('Đổi phòng thi'), time: L('Đổi giờ thi'), other: L('Đổi lịch thi') });
      const ev = u.new && evExam({ ...u, ...u.new });
      return { ...u, ...c, label: c.title, when: `${L(u.term)}, ${c.when}`, ev, gcal: gcal(ev), tip: u.old ? L('Nhớ xóa sự kiện cũ trong lịch của bạn.') : '' };
    }
    if (u.type === 'class') {
      const c = changeOf(u, classTime, { added: L('Có lớp mới'), removed: L('Không còn trong lịch học'), room: L('Đổi phòng học'), time: L('Đổi giờ học'), other: L('Đổi tuần học') });
      const ev = u.new?.start && evClass({ ...u, ...u.new }, nextDate(u.new));
      return { ...u, ...c, title: `${c.title}: ${c.when}`, ev, gcal: gcal(ev) };
    }
    const x = {
      deadline: () => ({ title: L('{name} chưa nộp, hạn {due}', { name: u.name, due: when(u.due) }), ev: evDue(u) }),
      assignment: () => u.due ? { title: L('{name}, hạn {due}', { name: u.name, due: dm(new Date(u.due)) }), ev: evDue(u) } : {},
      file: () => ({ title: L('{name} có bản mới', u) }),
    }[u.type]?.() || {};
    return { ...u, title: u.name, ...x, gcal: gcal(x.ev) };
  };
  const added = new Set();
  // Someone who adds the new exam time may still have the old event. A removed exam always needs the reminder.
  const item = (u, compact) => { const x = say(u); return U.UpdateItem({ ...x, compact, tip: x.gone || added.has(u.id) ? x.tip : '' }); };

  // Deadlines
  const due = d => { const t = new Date(d.due), open = d.status !== 'sent' && d.status !== 'graded', n = daysTo(t); return { ...d, open, t, time: hm(t), day: rel(t)?.toLowerCase() || dow(t) + ' ' + dm(t), urgency: !open ? '' : t < NOW ? 'overdue' : n <= 3 ? 'soon' : n <= 7 ? 'week' : '', gcal: gcal(evDue({ ...d, name: d.title })) }; };
  const dues = () => D.deadlines.map(due).sort((a, b) => a.t - b.t);
  const weekClasses = () => { const last = isoDate(new Date(NOW.getFullYear(), NOW.getMonth(), NOW.getDate() + 6)); return D.classes.flatMap(c => c.dates.map(d => ({ ...c, d }))).filter(c => c.d <= last && `${c.d}T${c.end}` > D.now).sort((a, b) => (a.d + a.start).localeCompare(b.d + b.start)); };

  // Exams
  const isPast = e => !!e.date && (e.end || e.start || e.date + 'T23:59') < D.now;
  const examsInOrder = () => [...D.exams].sort((a, b) => isPast(a) - isPast(b) || (a.start || a.date || '9').localeCompare(b.start || b.date || '9'));
  // Jokes next to the exams, from exam-messages.json. Without that file the exams still show their status.
  let examMessages = null;
  function examStage(e) {
    const stage = (status, entry) => ({ status, wish: entry?.[S.lang], emoji: entry?.emoji });
    if (!e.date) return {};
    if (isPast(e)) return stage(L('Đã thi|status'), examMessages?.done);
    if (e.start && e.start <= D.now) return stage(L('Đang thi'), examMessages?.in_progress);
    const n = daysTo(new Date(e.date + 'T00:00'));
    return stage(n === 0 ? L('Hôm nay') : n === 1 ? L('Ngày mai') : L('Còn {n} ngày', { n }), examMessages?.days_left?.find(entry => n <= entry.up_to));
  }
  const nextCheck = () => D.job.next_check && hm(new Date(D.job.next_check));
  const checkButton = () => Button({ label: nextCheck() && !running() ? L('Check lại lúc {time}', { time: nextCheck() }) : L('Check ngay'), icon: 'refresh-cw', act: 'check', busy: busy(), disabled: !!running() || !!nextCheck() });

  function examList() {
    const row = e => `<article class="row ${isPast(e) ? 'past' : ''}"><div class="t"><p class="name">${esc(e.course)}</p><p class="sub num">${esc(L(e.term))}, ${examTime(e)}</p><p class="sub">${esc(e.code)}, ${esc(e.group)}</p>${e.from ? `<p class="moved">${Icon('file-pen-line')}${esc(L('Đổi từ {from}', e))}</p>` : ''}</div>${U.RoomPlate({ room: e.room })}${isPast(e) || !e.start ? '' : `<div class="acts">${Button({ label: L('Thêm vào lịch'), href: gcal(evExam(e)), name: L('Thêm vào lịch') + ': ' + e.course })}</div>`}</article>`;
    const sorted = examsInOrder(), section = (title, list) => list.length ? `<section class="exams"><h2>${title}</h2><div class="card">${list.map(row).join('')}</div></section>` : '';
    return section(L('Sắp thi'), sorted.filter(e => !isPast(e))) + section(L('Đã thi'), sorted.filter(isPast)) || U.EmptyState({ plain: true, title: L('Chưa có lịch thi') });
  }

  const isoDate = d => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
  function weekView() {
    const mon = new Date(NOW.getFullYear(), NOW.getMonth(), NOW.getDate() - (NOW.getDay() + 6) % 7 + S.week * 7), dayCount = D.classes.some(c => c.dow === 0) ? 7 : 6;
    const days = Array.from({ length: dayCount }, (_, i) => new Date(mon.getFullYear(), mon.getMonth(), mon.getDate() + i)), last = new Date(mon.getFullYear(), mon.getMonth(), mon.getDate() + 6);
    const at = d => D.classes.filter(c => c.dates.includes(isoDate(d))).sort((a, b) => a.start.localeCompare(b.start)), any = days.some(d => at(d).length);
    const shown = days.flatMap(at), week = any && weekTimeline(shown);
    const grid = any && `<div class="timetable card" style="--days:${dayCount};--rows:${week.rowCount}">${days.map((d, i) => `<div class="dh ${daysTo(d) ? '' : 'today'}" style="grid-row:1;grid-column:${i + 2}"><b>${cap(dow(d))}</b><span class="num">${dm(d)}${daysTo(d) ? '' : `<span class="sr">, ${L('hôm nay')}</span>`}</span></div><div class="rule" style="grid-column:${i + 2}"></div>`).join('')}
        ${week.hours.map(h => `<div class="hour num" style="grid-row:${h.line}/span 2">${p2(h.hour)}:00</div>`).join('')}
        ${week.gaps.map(g => `<div class="gap num" style="grid-row:${g.line}">${L('Trống {from}–{to}', { from: p2(g.from) + ':00', to: p2(g.to) + ':00' })}</div>`).join('')}
        ${days.flatMap((d, i) => at(d).map(c => U.ClassBlock(c).replace('<div ', `<div style="grid-column:${i + 2};grid-row:${week.row(c.start)}/${week.row(c.end)}" `))).join('')}</div>
      <ul class="daylist">${days.filter(d => at(d).length).map(d => `<li><h2>${dayName(d)}</h2>${at(d).map(U.ClassBlock).join('')}</li>`).join('')}</ul>`;
    return `<div class="acts"><b class="num">${dm(days[0])} – ${dm(last)}</b>${Button({ icon: 'chevron-left', kind: 'quiet', name: L('Tuần trước'), act: 'week', id: '-1' })}${Button({ label: L('Tuần này'), act: 'week', id: '0', disabled: !S.week })}${Button({ icon: 'chevron-right', kind: 'quiet', name: L('Tuần sau'), act: 'week', id: '1' })}</div></div>
      ${any ? grid : U.EmptyState({ plain: true, title: L('Tuần này không có lịch học') })}
      ${D.loose.length ? `<section><h2>${L('Chưa có giờ')}</h2><div class="loose">${D.loose.map(U.ClassBlock).join('')}</div></section>` : ''}`;
  }

  const V = {
    overview() {
      const un = unread().sort((a, b) => rank(a) - rank(b)), ex = un.filter(u => u.type === 'exam'), listed = u => u.type === 'deadline' && due3.some(d => d.link && d.link === u.link);
      const due3 = dues().filter(d => d.urgency && d.urgency !== 'week'), missed = failed().map(([site]) => site);
      // A reminder for work that is already under Hạn nộp would only say it twice.
      const rest = un.filter(u => u.type !== 'exam' && !listed(u));
      const title = !hasData() ? L(busy() ? 'Đang check lần đầu' : 'Chưa check lần nào') : un.length ? L('{n} cập nhật mới', { n: un.length }) : missed.length ? L('Chưa check được hết') : L('Không có gì mới');
      // Never say nothing changed on a site that could not be checked.
      const gap = missed.length && !busy() ? L('Chưa check được {sites}.', { sites: missed.join(', ') }) : '';
      const top = ex.length ? `<h2 class="sr">${L('Lịch thi vừa đổi')}</h2>${ex.map(u => item(u)).join('')}` : '';
      const examRows = examsInOrder().map(e => U.NextUp({ room: e.room, course: e.course, when: cap(examTime(e)), past: isPast(e), ...examStage(e) })).join('');
      const classRows = weekClasses().map(c => U.NextUp({ room: c.room, course: c.course, when: [cap(rel(new Date(c.d + 'T00:00')) || dayMonth(c.d)), `${c.start}–${c.end}`, c.campus].filter(Boolean).join(', ') })).join('');
      const block = (name, title, rows, none) => `<section class="${name}"><h2>${title}</h2><div class="card">${rows || `<p class="row">${none}</p>`}</div></section>`;
      return `<div class="head"><div><h1>${title}</h1>${gap ? `<p class="lead">${gap}</p>` : ''}</div>
        <div class="acts"><span class="sub num" role="status">${busy() ? L('Đang check…') : checkedAt()}</span>${checkButton()}</div></div>${banners()}
      <div class="home ${top ? '' : rest.length ? 'calm' : 'plan'}">${top ? `<div class="slot">${top}</div>` : ''}
        <div class="aside">${block('due3', L('Hạn nộp'), due3.map(d => U.DeadlineItem({ ...d, compact: true })).join(''), L('Không có bài nào'))}
        ${block('exams-all', L('Lịch thi'), examRows, L('Chưa có lịch thi'))}
        ${block('classes-week', L('Lớp trong 7 ngày tới'), classRows, L('Không có lớp nào'))}</div>
        ${rest.length ? `<section class="rest"><h2>${L('Mới')}</h2><div class="card">${rest.slice(0, 4).map(u => item(u, true)).join('')}<a class="all" href="#updates">${L('Xem tất cả')}${Icon('chevron-right')}</a></div></section>` : ''}
      </div>`;
    },

    updates() {
      const all = S.updates, n = unread().length, vis = all.filter(u => (S.read === 'all' || !u.read) && (S.course === 'all' || u.code === S.course)), list = vis.filter(u => S.type === 'all' || u.type === S.type);
      const types = RANK.filter(t => all.some(u => u.type === t)), days = [...new Set(list.map(u => u.date))].sort().reverse();
      if (!all.length) return `<h1>${L('Cập nhật')}</h1>${banners()}${U.EmptyState({ title: L('Chưa có cập nhật'), text: L('Thay đổi sẽ hiện sau lần check tới.') })}`;
      const day = d => { const l = list.filter(u => u.date === d).sort((a, b) => rank(a) - rank(b)), ex = l.filter(u => u.type === 'exam'), o = l.filter(u => u.type !== 'exam'); return `<section class="day"><h2>${dayName(new Date(d + 'T00:00'))}</h2>${ex.map(u => item(u)).join('')}${o.length ? `<div class="card">${o.map(u => item(u)).join('')}</div>` : ''}</section>`; };
      return `<div class="head"><h1>${L('Cập nhật')}</h1>${n ? Button({ label: L('Đọc hết'), icon: 'check-check', act: 'readall' }) : ''}</div>${banners()}
      <div class="filters">${U.Segmented({ name: 'read', label: L('Lọc theo trạng thái'), value: S.read, items: [['all', L('Tất cả')], ['new', L('Chưa đọc') + (n ? ` (${n})` : '')]] })}
        <select id="f-type" aria-label="${L('Loại')}"><option value="all">${L('Mọi loại')}</option>${types.map(t => `<option value="${t}" ${S.type === t ? 'selected' : ''}>${L(U.TYPES[t][0])} (${vis.filter(u => u.type === t).length})</option>`).join('')}</select>
        <select id="f-course" aria-label="${L('Môn')}"><option value="all">${L('Mọi môn')}</option>${courses().map(([k, v]) => `<option value="${k}" ${S.course === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></div>
      ${days.map(day).join('') || (S.read === 'new' && !n ? U.EmptyState({ quiet: true, title: L('Đã đọc hết') }) : U.EmptyState({ plain: true, title: L('Không có kết quả'), action: { label: L('Bỏ lọc'), act: 'clear' } }))}`;
    },

    schedule() {
      const sem = D.semester, name = sem ? L('Học kỳ {n}, {years}', { n: sem[4], years: `${sem.slice(0, 4)}–${+sem.slice(0, 4) + 1}` }) : '';
      const head = `<div class="head"><h1>${L('Lịch')}</h1><div class="acts"><span class="sub num">${name}</span>${Button({ label: L('Tải .ics'), icon: 'download', act: 'icsall', disabled: !D.classes.length && !D.exams.length, name: L('Tải .ics cả học kỳ') })}</div></div>${banners()}
        <div class="head">${U.Segmented({ name: 'tab', label: L('Loại lịch'), value: S.tab, items: [['class', L('Lịch học')], ['exam', L('Lịch thi')]] })}`;
      if (!sem) return head + `</div>${U.EmptyState({ plain: true, title: L('Chưa có dữ liệu học kỳ này') })}`;
      return head + (S.tab === 'exam' ? '</div>' + examList() : weekView());
    },

    deadlines() {
      const a = dues(), g = [[L('Quá hạn'), a.filter(d => d.urgency === 'overdue')], [L('3 ngày tới'), a.filter(d => d.urgency === 'soon')], [L('Để sau'), a.filter(d => d.open && (!d.urgency || d.urgency === 'week'))], [L('Đã xong'), a.filter(d => !d.open).reverse()]];
      return `<h1>${L('Hạn nộp')}</h1>${banners()}${g.filter(x => x[1].length).map(([t, l]) => `<section class="day"><h2>${t}</h2><div class="card">${l.map(d => U.DeadlineItem(d)).join('')}</div></section>`).join('') || U.EmptyState({ plain: true, title: L('Không có bài nào') })}`;
    },

    settings() {
      const s = D.settings, boot = D.autostart === null ? '' : U.Switch({ id: 'autostart', label: L('Chạy khi mở máy'), on: D.autostart });
      const group = (t, b) => `<section class="set"><h2>${t}</h2><div class="card">${b}</div></section>`, off = running() ? 'disabled' : '';
      const does = (label, act, id = '') => `<button type="button" class="do" data-act="${act}" data-id="${id}" ${off}>${esc(label)}</button>`;
      return `<h1>${L('Cài đặt')}</h1>${banners()}<div class="sets">
      ${group(L('Tài khoản'), `<p><b class="num">${esc(D.account)}</b><span class="sub">${failed().some(([, s]) => s.state === 'login') ? L('Hết phiên') : L('Đã đăng nhập')}</span></p>${does(L('Đăng nhập lại'), 'login')}${does(L('Đăng xuất'), 'logout')}`)}
      ${group(L('Chung'), `<label for="check_time">${L('Check mỗi ngày')}<input type="time" id="check_time" value="${esc(s.check_time)}" required></label>${boot}<label for="lang">${L('Ngôn ngữ')}<select id="lang">${LANGS.map(([k, n]) => `<option value="${k}" lang="${k}" ${k === S.lang ? 'selected' : ''}>${n}</option>`).join('')}</select></label><label for="theme">${L('Giao diện')}<select id="theme">${THEMES.map(([k, name]) => `<option value="${k}" ${k === theme() ? 'selected' : ''}>${name()}</option>`).join('')}</select></label>`)}
      ${group(L('Thông báo|settings'), U.Switch({ id: 'notify', label: L('Máy tính'), on: s.notify }) + does(L('Gửi thử'), 'test'))}
      ${group(L('Bật MCP'), U.Switch({ id: 'mcp', label: 'MCP', on: s.mcp }) + `<p class="sub">${L('Cho Claude, Codex hỏi lịch và hạn nộp của bạn.')}</p>` + (!s.mcp && aiButtons().length ? `<p class="sub">${L('MCP đang tắt, nhưng app AI vẫn mở phần kết nối mỗi lần chạy. Không dùng nữa thì gỡ ra.')}</p>` : '') + aiButtons().map(b => does(...b)).join('') + (s.mcp ? `<div class="command"><span class="sub">${L('Tự thêm: trong app AI, tạo MCP server mới kiểu STDIO, đặt tên hcmut-please rồi dán lệnh dưới đây. Custom connector bằng URL (như trên claude.ai) không dùng được, vì app chỉ chạy trên máy bạn.')}</span><code tabindex="0">${esc(D.mcp_command)}</code>${Button({ label: L('Sao chép'), icon: 'copy', act: 'copy' })}</div>` : ''))}
      ${group(L('Dữ liệu'), `<details class="log"><summary>${L('Nhật ký')}</summary><pre tabindex="0">${esc([...D.log].reverse().join('\n')) || L('Chưa có gì')}</pre></details>` + does(L('Xóa toàn bộ dữ liệu'), 'wipe'))}
      <p class="sub foot" lang="en">Just a side project, not an official product. Probably held together by coffee and bugs. Use at your own risk. ☕🐛</p></div>`;
    },
  };

  const LOGIN_FAILED = { cancelled: 'Đã hủy đăng nhập.', timed_out: 'Quá thời gian đăng nhập.', browser_missing: 'Cần cài Chrome, Edge hoặc Brave.', lms_token_missing: 'LMS không cấp quyền truy cập.' };
  const CHECK_FAILED = { too_soon: 'Vừa check xong, đợi vài phút rồi check lại nhé.', busy: 'Đang có một lần check khác.', not_signed_in: 'Cần đăng nhập' };
  const checkMessage = job => job.updates ? L('Check xong, có {n} thay đổi', { n: job.updates }) : failed().length ? L('Chưa check được {sites}.', { sites: failed().map(([site]) => site).join(', ') }) : L('Check xong, không có thay đổi');
  const jobMessage = job => job.reason === 'cached' ? checkMessage(job) : job.kind === 'login' && job.reason && !(job.reason in CHECK_FAILED) ? L(LOGIN_FAILED[job.reason] || 'Đăng nhập chưa được, thử lại nhé.') : job.reason ? L(CHECK_FAILED[job.reason] || 'Có lỗi khi check, thử lại nhé.') : checkMessage(job);

  // An app that was added can be removed even while MCP is off, because it keeps starting the bridge.
  const AI_APPS = { claude: 'Claude', codex: 'Codex' };
  const aiButtons = () => Object.entries(AI_APPS).flatMap(([app, name]) => D.connected?.[app] ? [[L('Gỡ khỏi {name}', { name }), 'unlink', app]] : D.settings.mcp ? [[L('Thêm vào {name}', { name }), 'link', app]] : []);

  function setupView() {
    const waiting = running() === 'login', ok = !!D.account && !waiting, s = D.settings, last = D.job.last?.kind === 'login' && D.job.last.reason;
    const login = ok ? `<p class="sub num">${esc(D.account)}</p>` : waiting ? `<p class="sub">${L('Đăng nhập trong cửa sổ vừa mở. Đóng cửa sổ đó nếu muốn hủy.')}</p><div>${Button({ label: L('Đang chờ'), icon: 'refresh-cw', busy: true, disabled: true })}</div>`
      : `<p class="sub">${last ? esc(jobMessage(D.job.last)) : L('Mở trang đăng nhập của trường. App không lưu mật khẩu.')}</p><div>${Button({ label: last ? L('Thử lại') : L('Đăng nhập'), act: 'login', kind: 'primary', disabled: !!running() })}</div>`;
    return `<main id="main" tabindex="-1" class="setup">${U.Logo({ label: 'hcmut whisperer' })}<h1>${L('Thiết lập')}</h1>${U.Segmented({ name: 'lang', label: L('Ngôn ngữ'), value: S.lang, items: LANGS })}<ol class="card">${U.SetupStep({ no: 1, title: L('Đăng nhập HCMUT'), state: ok ? 'done' : 'now', body: login })}
    ${U.SetupStep({ no: 2, title: L('Thông báo|settings'), state: ok ? 'now' : 'wait', body: ok ? U.Switch({ id: 'notify', label: L('Máy tính'), on: s.notify }) + `<div>${Button({ label: L('Gửi thử'), act: 'test' })}</div>` : '' })}
    ${D.autostart === null ? '' : U.SetupStep({ no: 3, title: L('Khởi động (tùy chọn)'), state: ok ? 'now' : 'wait', body: ok ? U.Switch({ id: 'autostart', label: L('Chạy khi mở máy'), on: D.autostart }) + `<p class="sub">${L('App tự check lúc {time} mỗi ngày, khi máy đang mở.', { time: esc(s.check_time) })}</p>` : '' })}
    ${U.SetupStep({ no: D.autostart === null ? 3 : 4, title: L('Bật MCP (tùy chọn)'), state: ok ? 'now' : 'wait', body: ok ? U.Switch({ id: 'mcp', label: 'MCP', on: s.mcp }) + `<p class="sub">${L('Cho Claude, Codex hỏi lịch và hạn nộp của bạn.')}</p>` + `<div class="acts">${aiButtons().map(([label, act, id]) => Button({ label, act, id })).join('')}</div>` : '' })}</ol>
    ${ok ? `<div>${Button({ label: L('Xong'), kind: 'primary', act: 'finish' })}</div>` : ''}
    <p class="sub" lang="en">Just a side project, not an official product. Probably held together by coffee and bugs. Use at your own risk.</p></main>`;
  }
  const message = (title, text, button) => `<main id="main" tabindex="-1" class="gone">${U.Logo({ label: 'hcmut whisperer' })}<h1>${title}</h1><p>${text}</p>${button ? `<div>${Button({ label: L('Kết nối lại'), kind: 'primary', act: 'reconnect' })}</div>` : ''}</main>`;
  const VIEWS = {
    loading: () => message(L('Đang mở…'), ''),
    off: () => message(L('App đang tắt'), L('Mở hcmut whisperer trên máy rồi kết nối lại.'), true),
    locked: () => message(L('Cần mở lại từ app'), L('Chạy lệnh hcmut start để mở trang này.')),
  };

  let shown;
  function render() {
    const el = document.activeElement, key = el && (el.id ? '#' + CSS.escape(el.id) : el.dataset?.act ? `[data-act="${el.dataset.act}"][data-id="${CSS.escape(el.dataset.id || '')}"]` : ''), r = route(), n = unread().length;
    if (VIEWS[S.view]) $('#app').innerHTML = VIEWS[S.view]();
    else if (setup()) $('#app').innerHTML = setupView();
    else {
      // Narrow screens spend a full row on the sites only when one of them needs attention.
      const calm = sources().every(([, state]) => state === 'ok' || state === 'busy');
      $('#app').innerHTML = `<div class="shell"><header class="side"><p class="brand">${U.Logo()}hcmut whisperer</p>${calm ? U.Connected({ state: sources()[0][1] }) : ''}
      <nav aria-label="${L('Chính')}">${ROUTES.map(([k, l, i]) => `<a href="#${k}" ${k === r ? 'aria-current="page"' : ''}>${Icon(i)}<span>${l()}</span>${k === 'updates' && n ? `<span class="count">${n}<span class="sr"> ${L('chưa đọc')}</span></span>` : ''}</a>`).join('')}</nav>
      ${U.StatusList({ items: [...sources(), ['MCP', D.settings.mcp ? 'on' : 'off']], calm })}</header>
      <main id="main" tabindex="-1">${V[r]()}</main></div>`;
    }
    document.title = (n && S.view === 'ready' && !setup() ? `(${n}) ` : '') + 'hcmut whisperer';
    const view = S.view + r; if (key && shown === view) $(key)?.focus({ preventScroll: true }); shown = view;
  }

  // Keep the keyboard position after an update is read or restored. A mouse click must not scroll the page.
  let byKey = false;
  const focusOn = el => (el || $('#main'))?.focus({ preventScroll: !byKey });
  const readBtn = id => $(`#main [data-act=read][data-id="${CSS.escape(id)}"]`);
  const nextUnread = id => { const l = [...document.querySelectorAll('#main [data-act=read]')].map(b => b.dataset.id), i = l.indexOf(id); return l[i + 1] || l[i - 1]; };

  let tt;
  function toast(msg, undo) {
    clearTimeout(tt); $('#toast').innerHTML = `<div><span>${esc(msg)}</span>${undo ? Button({ label: L('Hoàn tác'), act: 'undo' }) : ''}</div>`; toast.undo = undo;
    tt = setTimeout(() => { $('#toast').innerHTML = ''; }, undo ? 7000 : 4000);
  }
  function ask(title, text, yes, fn) {
    $('#dialog').innerHTML = `<h2 id="dlg-title">${esc(title)}</h2><p>${esc(text)}</p><div class="acts">${Button({ label: L('Hủy'), act: 'dlg-no' })}${Button({ label: yes, act: 'dlg-yes' })}</div>`; ask.fn = fn; $('#dialog').showModal(); $('#dialog [data-act=dlg-no]').focus();
  }

  // The app answers on this computer only. While a job runs it is asked every second, otherwise once a minute.
  let seenJob = null, pollTimer;
  async function call(path, body) {
    const response = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!response.ok) throw Object.assign(new Error(path), { status: response.status });
    return response.json();
  }
  let drawn = '', languageSent = false;
  // Notifications and the menu bar icon use the language chosen here.
  const saveLanguage = () => { if (D.settings.language !== S.lang) call('/api/settings', { language: S.lang }).catch(() => {}); };
  async function refresh() {
    clearTimeout(pollTimer);
    const view = S.view;
    try {
      examMessages ??= await call('/exam-messages.json').catch(() => null);
      const next = await call('/api/state'), job = next.job.last, finished = job && seenJob !== null && job.id !== seenJob;
      D = next; NOW = new Date(D.now); S.updates = D.updates; S.view = 'ready'; seenJob = job ? job.id : 0;
      if (finished && job.kind !== 'scheduled' && !(setup() && job.reason)) toast(jobMessage(job));
      if (!languageSent) { languageSent = true; saveLanguage(); }
    } catch (e) { S.view = e.status === 401 ? 'locked' : 'off'; }
    // Redrawing closes open menus, so only do it when something other than the clock changed.
    const key = JSON.stringify({ ...D, now: D?.now.slice(0, 10), view: S.view, stages: D?.exams.map(e => examStage(e)), classes: D && weekClasses().length });
    if (key !== drawn || view !== S.view) { drawn = key; render(); }
    const wait = D?.job.next_check ? Math.max(1000, new Date(D.job.next_check) - Date.now()) : 60000;
    if (S.view === 'ready') pollTimer = setTimeout(refresh, running() ? 1000 : Math.min(wait, 60000));
  }
  async function send(path, body = {}) {
    try { await call(path, body); } catch (e) { toast(e.status === 429 ? L('Vừa check xong, đợi vài phút rồi check lại nhé.') : e.status === 409 ? L('Đang bận, thử lại sau ít phút.') : L('Chưa làm được, thử lại nhé.')); }
    await refresh();
  }
  const setRead = (list, read) => { list.forEach(u => u.read = read); render(); return send('/api/updates/read', { ids: list.map(u => u.id), read }); };
  const byId = id => S.updates.find(u => u.id === id);

  async function editAiApp(path, app, done) {
    const name = AI_APPS[app];
    try { await call(path, { app }); toast(L(done, { name })); }
    catch (e) { toast(e.status === 422 ? L('Không thấy {name} hoặc không sửa được file cấu hình.', { name }) : L('Chưa làm được, thử lại nhé.')); }
    await refresh();
  }

  // On Tổng quan a read exam card leaves the page, so let the eye follow it.
  async function foldAway(id) {
    const card = $(`.home .exam[data-key="${CSS.escape(id)}"]`);
    if (!card || matchMedia('(prefers-reduced-motion:reduce)').matches) return;
    card.inert = true; card.style.overflow = 'hidden';
    card.animate([{ height: card.offsetHeight + 'px' }, { height: 0, paddingBlock: 0, opacity: 0 }], { duration: 300, easing: 'cubic-bezier(.32,.72,0,1)', fill: 'forwards' });
    await new Promise(done => setTimeout(done, 300));
  }

  // Only noted on this computer. Nothing is sent to the LMS.
  async function markSubmitted(id, submitted) {
    try { await call('/api/assignments/submitted', { id, submitted }); } catch { toast(L('Chưa làm được, thử lại nhé.')); return; }
    await refresh(); focusOn();
    if (submitted) toast(L('Đã đánh dấu đã nộp'), () => { markSubmitted(id, false); });
  }

  const ACT = {
    skip: () => $('#main').focus(),
    read: async id => { const next = nextUnread(id); await foldAway(id); setRead([byId(id)], true); focusOn(next && readBtn(next)); toast(L('Đã xem|toast'), () => { setRead([byId(id)], false); return id; }); },
    unread: id => { setRead([byId(id)], false); focusOn(readBtn(id)); },
    readall: () => { const ids = unread().map(u => u.id); setRead(ids.map(byId), true); focusOn(); toast(L('Đã đọc {n} cập nhật', { n: ids.length }), () => { setRead(ids.map(byId), false); return ids[0]; }); },
    undo: () => { const id = toast.undo?.(); $('#toast').innerHTML = ''; render(); focusOn(id && readBtn(id)); },
    filter: id => { const [k, v] = id.split(':'); if (k === 'lang') return speak(v); S[k] = v; render(); },
    submit: id => markSubmitted(id, true),
    unsubmit: id => markSubmitted(id, false),
    clear: () => { S.read = S.type = S.course = 'all'; render(); },
    week: id => { S.week = +id ? S.week + +id : 0; render(); },
    added: id => { added.add(id); setTimeout(render); },
    ics: id => { const u = byId(id), d = D.deadlines.find(d => d.id === id); u ? download(`${u.type === 'exam' ? L('lich-thi') : u.type === 'class' ? L('lich-hoc') : L('han-nop')}-${u.code}.ics`, [say(u).ev]) : download(`${L('han-nop')}-${d.code}.ics`, [evDue({ ...d, name: d.title })]); },
    icsall: () => download(`${L('hoc-ky')}-${D.semester}.ics`, [...D.classes.flatMap(c => c.dates.map(d => evClass(c, d))), ...D.exams.map(evExam)].filter(Boolean)),
    check: () => send('/api/check'),
    login: () => { toast(L('Đang mở trang đăng nhập')); send('/api/login'); },
    reconnect: refresh,
    test: async () => { await send('/api/notify-test'); toast(L('Đã gửi')); },
    link: app => editAiApp('/api/connect', app, 'Đã thêm. Khởi động lại {name} để dùng.'),
    unlink: app => editAiApp('/api/disconnect', app, 'Đã gỡ. Thoát hẳn {name} rồi mở lại để dừng kết nối.'),
    copy: () => navigator.clipboard.writeText(D.mcp_command).then(() => toast(L('Đã sao chép')), () => toast(L('Không sao chép được'))),
    finish: () => send('/api/settings', { setup_done: true }),
    logout: () => ask(L('Đăng xuất?'), L('App sẽ ngừng check.'), L('Đăng xuất'), () => send('/api/logout')),
    wipe: () => ask(L('Xóa toàn bộ dữ liệu?'), L('Không thể hoàn tác.'), L('Xóa'), () => send('/api/wipe')),
    'dlg-yes': () => { $('#dialog').close(); ask.fn(); }, 'dlg-no': () => $('#dialog').close(),
  };
  document.addEventListener('click', e => {
    document.querySelectorAll('.more[open]').forEach(m => { if (!m.contains(e.target) || e.target.closest('.menu')) m.open = false; });
    const b = e.target.closest('[data-act]'); if (!b || b.disabled) return;
    byKey = e.detail === 0;
    if (b.dataset.act === 'skip') e.preventDefault();
    ACT[b.dataset.act]?.(b.dataset.id);
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { const m = $('.more[open]'); if (m) { m.open = false; m.querySelector('summary').focus(); } } });
  document.addEventListener('change', e => {
    const { id, value, checked } = e.target;
    if (id === 'lang') { speak(value); return; }
    if (id === 'notify' || id === 'autostart' || id === 'mcp') { send('/api/settings', { [id]: checked }); return; }
    if (id === 'check_time') { if (value) send('/api/settings', { check_time: value }); return; }
    if (id === 'theme') { setTheme(value); return; }
    if (id === 'f-course') S.course = value; else if (id === 'f-type') S.type = value; else return;
    render();
  });
  addEventListener('hashchange', () => { if (location.hash === '#main') return; render(); scrollTo(0, 0); });

  // The choice is remembered on this computer.
  function speak(l) {
    S.lang = l; U.setLang(l); document.documentElement.lang = l; try { localStorage.setItem('lang', l); } catch {}
    $('.skip').textContent = L('Đến nội dung chính'); $('#toast').innerHTML = ''; render();
    if (S.view === 'ready') { saveLanguage(); D.settings.language = l; }
  }
  addEventListener('focus', () => { if (S.view === 'ready' || S.view === 'off') refresh(); });
  speak(S.lang); refresh();
})();
