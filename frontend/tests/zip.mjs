/** Leitor de ZIP só para os testes, com a descompressão do Node.js: independente do escritor da interface. */
import { inflateRawSync, crc32 } from 'node:zlib';
import assert from 'node:assert/strict';

export function readZip(buf) {
  const end = buf.length - 22;
  assert.equal(buf.readUInt32LE(end), 0x06054b50, 'fim do zip');
  const out = new Map();
  let at = buf.readUInt32LE(end + 16);
  for (let n = buf.readUInt16LE(end + 10); n > 0; n--) {
    assert.equal(buf.readUInt32LE(at), 0x02014b50, 'índice do zip');
    const [method, crc, packed, size] = [
      buf.readUInt16LE(at + 10),
      buf.readUInt32LE(at + 16),
      buf.readUInt32LE(at + 20),
      buf.readUInt32LE(at + 24),
    ];
    const len = buf.readUInt16LE(at + 28);
    const name = buf.toString('utf8', at + 46, at + 46 + len);
    const local = buf.readUInt32LE(at + 42);
    const from = local + 30 + buf.readUInt16LE(local + 26) + buf.readUInt16LE(local + 28);
    const raw = buf.subarray(from, from + packed);
    const data = method === 8 ? inflateRawSync(raw) : raw;
    assert.equal(data.length, size, name);
    if (crc32) assert.equal(crc32(data), crc, name);
    out.set(name, data);
    at += 46 + len + buf.readUInt16LE(at + 30) + buf.readUInt16LE(at + 32);
  }
  return out;
}
