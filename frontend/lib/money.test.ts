import { formatMoneySafe, formatNaira, moneyDelta, parseMoney } from "./money";

function assert(condition: boolean, message: string) {
  if (!condition) throw new Error(message);
}

const formatCases: Array<[string, string, string?]> = [
  ["2000000", "₦2,000,000.00"],
  ["2000000.00", "₦2,000,000.00"],
  ["150000.5", "₦150,000.50"],
  ["0", "₦0.00"],
  ["0.01", "₦0.01"],
  ["-45000.25", "-₦45,000.25"],
  ["1000", "$1,000.00", "USD"],
  ["1000", "£1,000.00", "GBP"],
  ["1000", "CHF 1'000.00", "CHF"],
];

for (const [input, expected, currency] of formatCases) {
  const got = formatNaira(input, currency);
  assert(got === expected, `formatNaira(${input}, ${currency ?? "NGN"}) => ${got}, expected ${expected}`);
}

assert(parseMoney("90") === "90.00", "parseMoney should pad cents");
assert(parseMoney("90.5") === "90.50", "parseMoney should pad single fractional digit");
assert(parseMoney("-12.3") === "-12.30", "parseMoney should keep sign");

assert(formatMoneySafe("123.45") === "₦123.45", "safe formatter should format valid values");
assert(formatMoneySafe(undefined) === "—", "safe formatter should handle undefined");
assert(formatMoneySafe(null) === "—", "safe formatter should handle null");
assert(formatMoneySafe(123) === "—", "safe formatter should handle non-string values");
assert(formatMoneySafe("not-money") === "—", "safe formatter should handle malformed values");

assert(moneyDelta("150.00", "100.00") === "50.00", "moneyDelta should subtract positive values");
assert(moneyDelta("100.00", "150.00") === "-50.00", "moneyDelta should preserve negative results");
assert(moneyDelta("-10.25", "5.10") === "-15.35", "moneyDelta should handle signed values");
assert(
  moneyDelta("999999999999999999999999.99", "999999999999999999999999.98") === "0.01",
  "moneyDelta should retain cent precision for very large values",
);

let threw = false;
try {
  parseMoney("abc");
} catch {
  threw = true;
}
assert(threw, "parseMoney should reject non-decimal");

threw = false;
try {
  parseMoney("1.234");
} catch {
  threw = true;
}
assert(threw, "parseMoney should reject >2 fractional digits");

console.log("money tests ok");
