/**
 * A tiny made-up trade log, built while the test runs.
 *
 * The repository holds no spreadsheet files, so that a real one can never slip in.
 */
import { crc32 } from 'node:zlib';

type Cell = string | number | Date;

const HEADERS = [
  '#',
  'Ticker',
  'Setup',
  'Entry Date',
  'Entry Price',
  'Stop Loss',
  'Total Shares',
  'Final Date',
  'Notes',
  'Commission $',
  'Borrow Fee $',
  'Net P&L $',
];

const day = (d: number) => new Date(Date.UTC(2024, 2, d));

const ROWS: Cell[][] = [
  ['TRADE LOG'],
  ['explanation'],
  HEADERS,
  [
    1,
    'ZZIMP',
    'made-up setup',
    day(4),
    50,
    45,
    10,
    day(6),
    'a made-up note from the workbook',
    2,
    0,
    98,
  ],
  [1, 'ZZNONE', 'breakout', day(11), 50, 45, 10, day(13), 'made-up note', 2, 0, 98],
];

function cell(value: Cell, ref: string) {
  if (value instanceof Date)
    return `<c r="${ref}" t="d"><v>${value.toISOString().slice(0, 19)}</v></c>`;
  if (typeof value === 'number') return `<c r="${ref}"><v>${value}</v></c>`;
  const text = value.replaceAll('&', '&amp;').replaceAll('<', '&lt;');
  return `<c r="${ref}" t="inlineStr"><is><t>${text}</t></is></c>`;
}

const sheet = ROWS.map(
  (row, r) =>
    `<row r="${r + 1}">${row.map((v, c) => cell(v, `${'ABCDEFGHIJKL'[c]}${r + 1}`)).join('')}</row>`,
).join('');

const MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const DOCS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const PACKAGE = 'http://schemas.openxmlformats.org/package/2006';
const TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml';

const PARTS = {
  '[Content_Types].xml': `<Types xmlns="${PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/xl/workbook.xml" ContentType="${TYPE}.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="${TYPE}.worksheet+xml"/></Types>`,
  '_rels/.rels': `<Relationships xmlns="${PACKAGE}/relationships"><Relationship Id="rId1" Type="${DOCS}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
  'xl/workbook.xml': `<workbook xmlns="${MAIN}" xmlns:r="${DOCS}"><sheets><sheet name="Trade Log" sheetId="1" r:id="rId1"/></sheets></workbook>`,
  'xl/_rels/workbook.xml.rels': `<Relationships xmlns="${PACKAGE}/relationships"><Relationship Id="rId1" Type="${DOCS}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>`,
  'xl/worksheets/sheet1.xml': `<worksheet xmlns="${MAIN}"><sheetData>${sheet}</sheetData></worksheet>`,
};

/** The parts stored without compression, which is all a zip file needs. */
function zip(parts: Record<string, string>) {
  const files: Buffer[] = [];
  const index: Buffer[] = [];
  let offset = 0;
  for (const [name, text] of Object.entries(parts)) {
    const path = Buffer.from(name);
    const data = Buffer.from(text);
    const shared = Buffer.alloc(26); // version, flags, method, time, date, crc, sizes, name length
    shared.writeUInt16LE(20, 0);
    shared.writeUInt32LE(crc32(data), 10);
    shared.writeUInt32LE(data.length, 14);
    shared.writeUInt32LE(data.length, 18);
    shared.writeUInt16LE(path.length, 22);
    const local = Buffer.concat([Buffer.from('PK\x03\x04'), shared, path, data]);
    const entry = Buffer.alloc(46);
    entry.write('PK\x01\x02');
    entry.writeUInt16LE(20, 4);
    shared.copy(entry, 6, 0, 26);
    entry.writeUInt32LE(offset, 42);
    index.push(entry, path);
    files.push(local);
    offset += local.length;
  }
  const directory = Buffer.concat(index);
  const end = Buffer.alloc(22);
  end.write('PK\x05\x06');
  end.writeUInt16LE(files.length, 8);
  end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...files, directory, end]);
}

export const madeUpWorkbook = {
  name: 'made-up.xlsx',
  mimeType: `${TYPE}.sheet`,
  buffer: zip(PARTS),
};
