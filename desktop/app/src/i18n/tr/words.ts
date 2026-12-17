/**
 * Short catalogue labels that are words of the app's own question flow, in
 * Turkish, keyed by the catalogue's English label: the study kinds (B1), the
 * outside loads (B5) and the rigor levels (B7, their line and tier). They show
 * on every screen of a Turkish window (B1, B5, B7, the sentence bar, C4, Home's
 * cards), so i18n/text.ts translateText says them in Turkish. The catalogue's
 * longer sentences (a method's limits, a question's reason) stay as they are.
 */
export const catalogueWordsTr: Record<string, string> = {
  // study kinds (g4catalog StudyType.label)
  "Watch it happen": "Olanı izle",
  "Find where it settles": "Nerede dengelendiğini bul",
  "Find when it crosses a line": "Bir çizgiyi ne zaman geçtiğini bul",
  "Find how long it lasts": "Ne kadar dayandığını bul",
  "Find the value that works": "İşe yarayan değeri bul",
  "Find the best one": "En iyisini bul",
  "Match measurements": "Ölçümlere uydur",
  "Map a range": "Bir aralığı haritala",
  "Find what matters": "Neyin önemli olduğunu bul",
  "Find how sure we are": "Ne kadar emin olduğumuzu bul",
  "Find the worst case": "En kötü durumu bul",
  "Compare two": "İkisini karşılaştır",
  "Check the answer is resolved": "Cevabın çözünürlüğünü denetle",
  "Find what to include": "Neyin dahil edileceğini bul",
  "Check nothing moved": "Hiçbir şeyin kaymadığını denetle",
  // outside loads (g4catalog Load.label)
  "Ambient pressure": "Ortam basıncı",
  "Heating power": "Isıtma gücü",
  "Dose rate": "Doz hızı",
  "Displacement dose rate": "Yer değiştirme doz hızı",
  "Applied stress": "Uygulanan gerilme",
  "Applied force": "Uygulanan kuvvet",
  "Imposed strain rate": "Uygulanan şekil değiştirme hızı",
  "Neutron flux": "Nötron akısı",
  "Electrical current": "Elektrik akımı",
  "Coolant flow": "Soğutucu akışı",
  // rigor levels (B7): the level, what it is for, its tier
  "Rough sizing": "Kaba boyutlandırma",
  "Design work": "Tasarım işi",
  Publishable: "Yayımlanabilir",
  "Safety or licensing case": "Güvenlik ya da lisans dosyası",
  "I want to know if this is even close": "Yakın mı, önce onu bilmek istiyorum",
  "numbers I will act on": "üzerine iş yapacağım sayılar",
  "I will have to defend these": "bunları savunmam gerekecek",
  "somebody audits this": "bunu biri denetleyecek",
  "Screening - simplified model; check its assumptions": "Tarama - basitleştirilmiş model; varsayımlarını denetle",
  "Working - more detail; validate for your application": "Çalışma - daha ayrıntılı; kendi uygulaman için doğrula",
  "Reference - specialist method; validation still required": "Referans - uzman yöntemi; doğrulama yine gerekli",
  // what a method computes (g4catalog.Capability.label), as C3 names it
  "Temperature": "Sıcaklık",
  "Convective cooling": "Konvektif soğuma",
  "A coolant flow over time": "Zamanla soğutucu akışı",
  // the film coefficient's hint on B5.heat_loss (g4catalog convection.correlation h)
  "A few tens for air, thousands for water, tens of thousands for boiling.": "Hava için birkaç on, su için binler, kaynama için on binler.",
};
