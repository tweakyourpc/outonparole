/**
 * Out on Parole: tools for your house's control sheet.
 *
 * Paste this into the sheet: Extensions > Apps Script, replace the code, Save, then reload the sheet.
 * An "Out on Parole" menu appears:
 *   - Pick a colour...    a colour picker for the selected cell; it writes the #hex and paints the cell
 *   - Set up dropdowns    lists for every column that has fixed choices (sides, counts, floors, pets, colours)
 *   - Paint colour cells  shows every colour in the sheet as a swatch
 * Colour cells also paint themselves as you type a colour word or #hex.
 *
 * Optional: Deploy > New deployment > Web app (Execute as: Me, Who has access: Anyone), then
 *   python3 tools/home_setup.py --control "https://script.google.com/macros/s/.../exec"
 * to serve the tabs to the game while the sheet itself stays private.
 *
 * Never put keys or passwords in the sheet: those stay in secrets.json on your computer.
 */
const TABS = ['Settings', 'Rooms', 'Windows', 'Pets', 'Devices'];

// the colour words the game understands (tools/home_config.py COLOR_NAMES)
const COLOURS = {
  black: '#161616', white: '#f2f1ec', brown: '#6b4428', chocolate: '#4a2c1c', tan: '#c49a6c', cream: '#e8dcc0',
  golden: '#d9a441', gold: '#d9a441', yellow: '#e0c060', red: '#9a4a2a', orange: '#e08a3a', ginger: '#d07a30',
  gray: '#8a8a8a', grey: '#8a8a8a', silver: '#b8bcc0', blue: '#7a8494', brindle: '#5a4028', fawn: '#c8a070',
  sable: '#6a4a2a', buff: '#e0c090', liver: '#5a3020', merle: '#8a8c94', calico: '#c89060', tabby: '#8a6a4a',
  navy: '#2c3e66', teal: '#2f7a7a', sage: '#9aab89', olive: '#6b7040', green: '#4f7a3a', forest: '#2f4f2f',
  beige: '#d8c8a8', ivory: '#f2eedc', charcoal: '#3a3c40', slate: '#5a6670', sky: '#9cc4e4', turquoise: '#40b0b0',
  purple: '#6a4a8a', lavender: '#b8a8d8', pink: '#e0a0b0', maroon: '#6a2028', rust: '#a0502a', sand: '#d8c49a',
  terracotta: '#c06a48', mint: '#a8d8b8', peach: '#f0c0a0', taupe: '#8a7a6a', khaki: '#c0b080', teak: '#a0703a',
  walnut: '#5a3a22', oak: '#b08a5a', cherry: '#7a3a2a', pine: '#d8b880',
};
const COLOUR_COLUMNS = { Rooms: ['wall_color', 'floor_color'], Pets: ['color', 'patch'] };
const COLOUR_SETTINGS = ['exterior', 'trim', 'roof', 'ceiling', 'lawn', 'fence_color'];

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Out on Parole')
    .addItem('Pick a colour...', 'pickColour')
    .addItem('Set up dropdowns', 'setupDropdowns')
    .addItem('Paint colour cells', 'paintAll')
    .addToUi();
}

/** #hex for "#5f86b5", "navy", "light gray", "dark teak"; null when it is not a colour */
function toHex(text) {
  const t = String(text || '').trim().toLowerCase();
  if (/^#?[0-9a-f]{6}$/.test(t)) return t.charAt(0) === '#' ? t : '#' + t;
  const words = t.replace(/-/g, ' ').split(/\s+/);
  const base = words.map(w => COLOURS[w]).find(Boolean);
  if (!base) return null;
  const k = words.includes('light') || words.includes('pale') ? 1.35 : words.includes('dark') ? 0.7 : 1;
  return '#' + [1, 3, 5].map(i => Math.min(255, Math.floor(parseInt(base.substr(i, 2), 16) * k))
    .toString(16).padStart(2, '0')).join('');
}

function isColourCell(sheet, row, col) {
  if (row < 2) return false;
  const name = sheet.getName();
  const head = String(sheet.getRange(1, col).getValue()).trim().toLowerCase();
  if ((COLOUR_COLUMNS[name] || []).includes(head)) return true;
  if (name === 'Settings' && head === 'value') {
    return COLOUR_SETTINGS.includes(String(sheet.getRange(row, 1).getValue()).trim().toLowerCase());
  }
  return false;
}

function paint(range) {
  const hex = toHex(range.getDisplayValue());
  if (!hex) { range.setBackground(null).setFontColor(null); return; }
  const r = parseInt(hex.substr(1, 2), 16), g = parseInt(hex.substr(3, 2), 16), b = parseInt(hex.substr(5, 2), 16);
  range.setBackground(hex).setFontColor(r * 0.3 + g * 0.59 + b * 0.11 > 140 ? '#000000' : '#ffffff');
}

function onEdit(e) {
  const r = e.range;
  if (r.getNumRows() === 1 && r.getNumColumns() === 1 && isColourCell(r.getSheet(), r.getRow(), r.getColumn())) paint(r);
}

function paintAll() {
  SpreadsheetApp.getActiveSpreadsheet().getSheets().forEach(sheet => {
    const rows = sheet.getLastRow(), cols = sheet.getLastColumn();
    for (let c = 1; c <= cols; c++)
      for (let r = 2; r <= rows; r++)
        if (isColourCell(sheet, r, c)) paint(sheet.getRange(r, c));
  });
}

function pickColour() {
  const cell = SpreadsheetApp.getActiveRange();
  const start = toHex(cell.getDisplayValue()) || '#5f86b5';
  const words = Object.keys(COLOURS).filter(w => w !== 'grey' && w !== 'gold')
    .map(w => `<button title="${w}" style="background:${COLOURS[w]}" onclick="pick('${COLOURS[w]}')"></button>`).join('');
  const html = HtmlService.createHtmlOutput(`
    <style>
      body { font: 14px sans-serif; margin: 12px; }
      input[type=color] { width: 100%; height: 90px; border: 0; padding: 0; }
      .grid { display: grid; grid-template-columns: repeat(8, 1fr); gap: 4px; margin: 10px 0; }
      .grid button { height: 26px; border: 1px solid #0003; border-radius: 4px; cursor: pointer; }
      .use { width: 100%; padding: 10px; font-size: 15px; margin-top: 8px; }
    </style>
    <p>Colour for the selected cell:</p>
    <input id="c" type="color" value="${start}">
    <p>Or one the game knows by name:</p>
    <div class="grid">${words}</div>
    <button class="use" onclick="google.script.run.withSuccessHandler(() => google.script.host.close()).setColour(document.getElementById('c').value)">Use this colour</button>
    <script>function pick(h) { document.getElementById('c').value = h; }</script>`)
    .setTitle('Pick a colour');
  SpreadsheetApp.getUi().showSidebar(html);
}

function setColour(hex) {
  const cell = SpreadsheetApp.getActiveRange();
  cell.setValue(hex);
  paint(cell);
}

function list(range, values) {
  range.setDataValidation(SpreadsheetApp.newDataValidation().requireValueInList(values, true).setAllowInvalid(true).build());
}

function setupDropdowns() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const tab = n => book.getSheetByName(n);
  const colours = Object.keys(COLOURS).filter(w => w !== 'grey' && w !== 'gold');
  const cols = (sheet, name) => {
    const head = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0].map(h => String(h).trim().toLowerCase());
    const i = head.indexOf(name);
    return i < 0 ? null : sheet.getRange(2, i + 1, 200, 1);
  };
  const s = tab('Settings');
  if (s) list(cols(s, 'key'), ['name', 'exterior', 'trim', 'roof', 'ceiling', 'siding', 'roof_pitch', 'lawn', 'fence_color',
    'fence_height', 'tv_size', 'fish', 'sync_on_start', 'jellyfin_mirror_device', 'jellyfin_play_on_real_tv', 'jellyfin_types']);
  const r = tab('Rooms');
  if (r) {
    list(cols(r, 'floor'), ['wood', 'tile', 'carpet', 'concrete', 'vinyl']);
    ['wall_color', 'floor_color'].forEach(c => cols(r, c) && list(cols(r, c), colours));
  }
  const w = tab('Windows');
  if (w) {
    if (r) cols(w, 'room').setDataValidation(SpreadsheetApp.newDataValidation()
      .requireValueInRange(r.getRange('A2:A200'), true).setAllowInvalid(false).build());
    list(cols(w, 'side'), ['N', 'E', 'S', 'W']);
    list(cols(w, 'count'), ['0', '1', '2', '3', '4']);
    list(cols(w, 'blinds'), ['yes', 'no']);
  }
  const p = tab('Pets');
  if (p) {
    list(cols(p, 'kind'), ['dog', 'cat']);
    ['color', 'patch'].forEach(c => cols(p, c) && list(cols(p, c), colours));
  }
  paintAll();
  SpreadsheetApp.getActiveSpreadsheet().toast('Dropdowns are set up. Colour cells also take any #hex, or use Pick a colour.');
}

/** optional web app: the tabs as JSON, for a sheet you keep private */
function doGet() {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const out = {};
  TABS.forEach(name => {
    const sheet = book.getSheetByName(name);
    if (!sheet) return;
    const rows = sheet.getDataRange().getDisplayValues();
    const head = rows.shift().map(h => String(h).trim().toLowerCase().replace(/ /g, '_'));
    out[name.toLowerCase()] = rows
      .filter(row => row.join('').trim())
      .map(row => Object.fromEntries(head.map((h, i) => [h, row[i]])));
  });
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}
