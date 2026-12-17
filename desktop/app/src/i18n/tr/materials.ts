/**
 * The catalogue's materials in Turkish, keyed by material id (catalog.materials' library; the id is the
 * catalogue's own name today). The standard Turkish engineering name; grade designations and trade
 * names kept as they are. A material not here (a person's own, a study's named mixture, a term with
 * no established Turkish name) is said as the catalogue says it. Read through i18n/materials.ts.
 */
export const materialNamesTr: Record<string, string> = {
  // water and coolants
  "Light water": "Hafif su",
  "Heavy water (D2O)": "Ağır su (D2O)",
  "Borated water (1200 ppm B)": "Borlu su (1200 ppm B)",
  "Liquid sodium": "Sıvı sodyum",
  "FLiBe (Li-7)": "FLiBe (Li-7)",
  // fuels
  "UO2, natural": "UO2, doğal",
  "UO2, 3.2% enriched": "UO2, %3,2 zenginleştirilmiş",
  "UO2, 4.95% enriched": "UO2, %4,95 zenginleştirilmiş",
  "UO2, depleted": "UO2, fakirleştirilmiş",
  "UO2 with 8% gadolinia": "UO2, %8 gadolinyum oksitli",
  "Uranium metal": "Metalik uranyum",
  // structural
  "316 stainless steel": "316 paslanmaz çelik",
  "304 stainless steel": "304 paslanmaz çelik",
  "Carbon steel": "Karbon çeliği",
  "Zircaloy-4": "Zircaloy-4",
  "Inconel 718": "Inconel 718",
  "Aluminium 6061": "Alüminyum 6061",
  Copper: "Bakır",
  Titanium: "Titanyum",
  // moderators and reflectors
  Graphite: "Grafit",
  Beryllium: "Berilyum",
  Polyethylene: "Polietilen",
  // absorbers and shielding
  "Boron carbide, natural": "Bor karbür, doğal",
  "Boron carbide, 90% B-10": "Bor karbür, %90 B-10",
  "Borated polyethylene (5% B)": "Borlu polietilen (%5 B)",
  Cadmium: "Kadmiyum",
  Hafnium: "Hafniyum",
  Lead: "Kurşun",
  Tungsten: "Tungsten",
  "Ordinary concrete": "Normal beton",
  // gases
  Air: "Hava",
  Helium: "Helyum",
  Argon: "Argon",
  "Carbon dioxide": "Karbondioksit",
  Vacuum: "Vakum",
  // organics and detectors
  "PMMA (Perspex)": "PMMA (Perspex)",
  "PTFE (Teflon)": "PTFE (Teflon)",
  Polystyrene: "Polistiren",
  Kapton: "Kapton",
  Epoxy: "Epoksi",
  Germanium: "Germanyum",
  "Sodium iodide": "Sodyum iyodür",
  BGO: "BGO",
  Silicon: "Silisyum",
};
