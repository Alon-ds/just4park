/** A known destination the driver can pick from the list. */
export interface Place {
  id: string;
  name: string;
  lat: number;
  lon: number;
  /** Other names the place is known by (used when searching). */
  aliases?: string[];
}

/** Built-in list of popular Tel Aviv destinations with coordinates. */
// Keep the original seven destination coordinates stable. New points are curated separately.
export const PLACES: Place[] = [
  { id: "dizengoff", name: "\u05db\u05d9\u05db\u05e8 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3", lat: 32.0777, lon: 34.7745, aliases: ["Dizengoff Square"] },
  { id: "rabin", name: "\u05db\u05d9\u05db\u05e8 \u05e8\u05d1\u05d9\u05df", lat: 32.0807, lon: 34.7806, aliases: ["Rabin Square"] },
  { id: "habima", name: "\u05ea\u05d9\u05d0\u05d8\u05e8\u05d5\u05df \u05d4\u05d1\u05d9\u05de\u05d4", lat: 32.0728, lon: 34.7794, aliases: ["Habima", "Habima Theater"] },
  { id: "carmel", name: "\u05e9\u05d5\u05e7 \u05d4\u05db\u05e8\u05de\u05dc", lat: 32.0687, lon: 34.7683, aliases: ["Carmel Market"] },
  { id: "sarona", name: "\u05e9\u05e8\u05d5\u05e0\u05d4", lat: 32.0719, lon: 34.7872, aliases: ["Sarona"] },
  { id: "jaffa", name: "\u05e0\u05de\u05dc \u05d9\u05e4\u05d5", lat: 32.0524, lon: 34.7506, aliases: ["Jaffa Port"] },
  { id: "hatachana", name: "\u05d4\u05ea\u05d7\u05e0\u05d4", lat: 32.0553, lon: 34.7594, aliases: ["Hatachana", "The Station"] },
  { id: "tel-aviv-port", name: "\u05e0\u05de\u05dc \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1", lat: 32.0964, lon: 34.7736, aliases: ["\u05e0\u05de\u05dc \u05ea\u05d0", "Tel Aviv Port", "Namal Tel Aviv"] },
  { id: "medinat-hakikar", name: "\u05db\u05d9\u05db\u05e8 \u05d4\u05de\u05d3\u05d9\u05e0\u05d4", lat: 32.0868637, lon: 34.7898471, aliases: ["\u05db\u05d9\u05db\u05e8 \u05de\u05d3\u05d9\u05e0\u05d4", "Kikar Hamedina"] },
  { id: "ichilov", name: "\u05d1\u05d9\u05ea \u05d7\u05d5\u05dc\u05d9\u05dd \u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1", lat: 32.080381, lon: 34.790155, aliases: ["\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1", "Ichilov", "Ichilov Hospital"] },
  { id: "azrieli", name: "\u05de\u05e8\u05db\u05d6 \u05e2\u05d6\u05e8\u05d9\u05d0\u05dc\u05d9", lat: 32.0747036, lon: 34.7919705, aliases: ["\u05e2\u05d6\u05e8\u05d9\u05d0\u05dc\u05d9", "Azrieli", "Azrieli Center"] },
  { id: "gordon-beach", name: "\u05d7\u05d5\u05e3 \u05d2\u05d5\u05e8\u05d3\u05d5\u05df", lat: 32.0831606, lon: 34.7676192, aliases: ["\u05d2\u05d5\u05e8\u05d3\u05d5\u05df", "Gordon Beach"] },
  { id: "rothschild-1", name: "\u05e9\u05d3\u05e8\u05d5\u05ea \u05e8\u05d5\u05d8\u05e9\u05d9\u05dc\u05d3 1", lat: 32.0631234, lon: 34.7689027, aliases: ["\u05e8\u05d5\u05d8\u05e9\u05d9\u05dc\u05d3 1", "Rothschild 1"] },
  { id: "levinsky-market", name: "\u05e9\u05d5\u05e7 \u05dc\u05d5\u05d9\u05e0\u05e1\u05e7\u05d9", lat: 32.0594465, lon: 34.7731156, aliases: ["\u05dc\u05d5\u05d9\u05e0\u05e1\u05e7\u05d9", "Levinsky Market"] },
  { id: "blumfield", name: "\u05d0\u05e6\u05d8\u05d3\u05d9\u05d5\u05df \u05d1\u05dc\u05d5\u05de\u05e4\u05d9\u05dc\u05d3", lat: 32.0500976, lon: 34.7636999, aliases: ["\u05d1\u05dc\u05d5\u05de\u05e4\u05d9\u05dc\u05d3", "Bloomfield Stadium"] },
  { id: "menora-mivtachim", name: "\u05d4\u05d9\u05db\u05dc \u05de\u05e0\u05d5\u05e8\u05d4 \u05de\u05d1\u05d8\u05d7\u05d9\u05dd", lat: 32.0611271, lon: 34.7913062, aliases: ["\u05de\u05e0\u05d5\u05e8\u05d4", "Menora Mivtachim Arena"] },
  { id: "ramat-aviv-mall", name: "\u05e7\u05e0\u05d9\u05d5\u05df \u05e8\u05de\u05ea \u05d0\u05d1\u05d9\u05d1", lat: 32.1121687, lon: 34.795753, aliases: ["\u05e8\u05de\u05ea \u05d0\u05d1\u05d9\u05d1", "Ramat Aviv Mall"] },
  { id: "tel-aviv-university", name: "\u05d0\u05d5\u05e0\u05d9\u05d1\u05e8\u05e1\u05d9\u05d8\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1", lat: 32.1123577, lon: 34.8050129, aliases: ["\u05d0\u05d5\u05e0\u05d9\u05d1\u05e8\u05e1\u05d9\u05d8\u05d4", "Tel Aviv University"] },
  { id: "expo-tel-aviv", name: "\u05d0\u05e7\u05e1\u05e4\u05d5 \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1", lat: 32.1054141, lon: 34.8084224, aliases: ["\u05de\u05e8\u05db\u05d6 \u05d4\u05d9\u05e8\u05d9\u05d3\u05d9\u05dd", "Expo Tel Aviv"] },
  { id: "barzel-20", name: "\u05d4\u05d1\u05e8\u05d6\u05dc 20, \u05e8\u05de\u05ea \u05d4\u05d7\u05d9\u05d9\u05dc", lat: 32.1078053, lon: 34.838592, aliases: ["\u05d4\u05d1\u05e8\u05d6\u05dc", "\u05e8\u05de\u05ea \u05d4\u05d7\u05d9\u05d9\u05dc", "Barzel 20", "Ramat Hahayal"] },
  { id: "shuster-center", name: "\u05de\u05e8\u05db\u05d6 \u05de\u05e1\u05d7\u05e8\u05d9 \u05e9\u05d5\u05e1\u05d8\u05e8", lat: 32.125016, lon: 34.801487, aliases: ["\u05e9\u05d5\u05e1\u05d8\u05e8", "Shuster Center"] },
  { id: "menachem-begin-park", name: "\u05e4\u05d0\u05e8\u05e7 \u05de\u05e0\u05d7\u05dd \u05d1\u05d2\u05d9\u05df", lat: 32.039254, lon: 34.8028537, aliases: ["\u05e4\u05d0\u05e8\u05e7 \u05d3\u05e8\u05d5\u05dd", "Menachem Begin Park"] },
];

/** Case-insensitive substring match on the place name or aliases. An empty query returns every place. */
export function filterPlaces(query: string): Place[] {
  const normalize = (value: string) => value.trim().toLocaleLowerCase().replace(/\s+/g, " ");
  const needle = normalize(query);
  if (needle === "") return PLACES;
  return PLACES.filter((place) =>
    [place.name, ...(place.aliases ?? [])].some((label) => normalize(label).includes(needle)),
  );
}

/** Default map centre: [lat, lon] in central Tel Aviv. */
export const TEL_AVIV_CENTER: [number, number] = [32.0780, 34.7740];

/** Google Maps directions link to the given coordinates. */
export function navigateUrl(lat: number, lon: number): string {
  return `https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}`;
}
