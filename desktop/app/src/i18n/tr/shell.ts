import type { shell } from "../en/shell";

/** Sonradan eklenen kabuk metinleri (kaydetme, dosya açma). */
export const shellTr: Record<keyof typeof shell, string> = {
  "shell.save.draft": "Taslaklarına kaydediliyor: {path}",
  "shell.save.file": "Dosyanın kendisine kaydediliyor: {path}",
  "shell.save.copy": "{name} dosyasının kopyası, taslaklarına kaydediliyor: {path}",
  "shell.save.copy_unsaved": "{name} dosyasının kopyası: ilk cevapta taslaklarına kaydedilir.",
  "shell.save.not_yet": "İlk cevapta taslaklarına kaydedilir.",
  "shell.save.nowhere": "Önizleme: değişiklikler kaydedilmez.",
  "shell.save.saving": "Kaydediliyor…",
  "shell.save.failed": "Kaydedilmedi: {why}",

  "shell.open.prompt": "Bunun üzerinde nasıl çalışalım?",
  "shell.open.why": "{name} başka bir yerden gelen bir çalışma. Kopya, o dosyayı olduğu gibi bırakır.",
  "shell.open.copy": "Kopyası üzerinde çalış",
  "shell.open.copy.hint": "Taslaklarına kaydedilir; dosyaya hiç yazılmaz.",
  "shell.open.edit": "Bu dosyayı düzenle",
  "shell.open.edit.hint": "Her cevap dosyanın içine kaydedilir.",
  "shell.open.opening": "Kopya açılıyor",
  "shell.machine.title": "Bu makine",
  "shell.machine.builtin": "{n} yerleşik yöntem",
  "shell.machine.builtin.one": "1 yerleşik yöntem",
  "shell.machine.engines": "{found}/{total} dış motor",
  "shell.machine.state.found": "Bulundu",
  "shell.machine.state.not_found": "Bulunamadı",
  "shell.machine.state.not_checked": "Henüz denetlenmedi",
  "shell.machine.state.unusable": "Bulundu, bağlandığı hâliyle kullanılamıyor",
  "shell.machine.runs": "Koşular nerede",
  "shell.machine.page": "Bu makine sayfası",
  "shell.drag": "Sürükleyerek döndür",
};