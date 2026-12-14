// stdin: JSON array of byte counts -> stdout: JSON array of grams CO2e per page view.
// Sustainable Web Design model v4 via CO2.js (@tgwf/co2, pinned in package.json), grey hosting,
// global average grid intensity (CO2.js defaults). One first visit, no caching ratio applied.
import { co2 } from "@tgwf/co2";
const model = new co2({ model: "swd", version: 4 });
let buf = "";
process.stdin.on("data", (d) => (buf += d));
process.stdin.on("end", () => {
  const bytes = JSON.parse(buf);
  process.stdout.write(JSON.stringify(bytes.map((b) => (b == null ? null : Number(model.perByte(b, false))))));
});
