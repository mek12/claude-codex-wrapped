# Claude Code ve Codex Wrapped

Bilgisayarındaki Claude Code ve Codex kayıtlarını kaydırmalı bir özete, paylaşım kartına ve kısa bir videoya dönüştürür. Skill ya da eklenti kurmana gerek yok, tek prompt yeterli.

[English](#english)

![Örnek verilerle hazırlanmış özet ekranları](docs/example.png)

Görseldeki kişi ve sayılar örnektir.

## Nasıl kullanılır?

Claude Code'u ya da Codex'i **kendi bilgisayarında** aç ve şunu yapıştır:

```
https://github.com/mek12/claude-codex-wrapped deposunu geçici bir klasöre indir ve INSTRUCTIONS.md dosyasındaki adımları izle. Bu bilgisayardaki Claude Code ve Codex kayıtlarımdan özetimi, kartımı ve videomu hazırla. Şirket, proje ve kişi adlarını yazma.
```

Asistan projeyi geçici olarak indirir, özetini bulunduğun klasörde `claude-codex-recap` adıyla bırakır ve indirdiklerini siler. Senin bir şey indirmen gerekmez.

İki araçtan yalnızca birini kullanıyorsan da çalışır. Tarayıcıdaki claude.ai ve ChatGPT bu kayıtları göremez.

## Neler gerekiyor?

- Python 3.9 ya da üstü
- Video için Node 22, Chrome ve ffmpeg (macOS'ta ffmpeg yerine Xcode araçlarındaki swift de olur)

Video araçları yoksa sayfayı Chrome ile açıp **Videoyu kaydet** düğmesini kullanabilirsin.

Videodaki müzik özgündür ve kodla üretilir, içinde hazır kayıt yoktur.

macOS'ta denendi. Linux ve Windows için destek yazıldı ama henüz denenmedi.

## Neden yılın tamamı çıkmayabilir?

Özet yalnızca bilgisayarında duran kayıtları sayar. Claude Code eski kayıtları varsayılan olarak [30 gün sonra silebilir](https://code.claude.com/docs/en/settings-reference). Kayıtların hangi tarihte başladığı sayfada ve kartta yazar.

## Verilerin

- Script'ler kayıtlarını yalnızca okur ve internete bağlanmaz. Bu projenin bir sunucusu yoktur.
- Konuları belirlemek için kullandığın asistan, sohbetlerinin ilk mesajından alınan kısa başlıkları ve klasör adlarını okur. Bu metinler Anthropic'e ya da OpenAI'a, o araçla yaptığın her konuşma gibi gider.
- Sayfada yalnızca ön adın, sayılar, tarihler, konu adları, ünvan ve gerekçesi görünür.
- Bu başlıkların yazıldığı ara dosya, özetin hazır olunca geçici klasörle birlikte silinir. Silinemezse asistan sana yerini söyler.
- Asistana özel adları yazmaması söylenir. Yine de paylaşmadan önce konu adlarını kendin kontrol et.

## Sayılar nasıl hesaplanıyor?

- **Mesaj:** Senin yazdıkların. Araç çıktıları, otomatik bildirimler ve alt ajanlara giden mesajlar sayılmaz.
- **Komut, dosya değişikliği, web araması:** Alt ajanların yaptıkları dahil. İki araç bunları farklı biçimde kaydettiği için birbiriyle karşılaştırma.
- **Konu ve ünvan:** Asistan seçer, bu yüzden yaklaşıktır. Beğenmezsen değiştirmesini iste.

## Örnek veriyle denemek

```
python3 scripts/build.py example
```

`example/recap.html` dosyasını tarayıcıda aç.

## English

Turns the Claude Code and Codex records on your computer into a swipeable recap, a share card and a short video with original, code-generated music. Open Claude Code or Codex **on your own computer** and paste:

```
Download https://github.com/mek12/claude-codex-wrapped to a temporary folder and follow the steps in INSTRUCTIONS.md. Make my recap, card and video in English from the Claude Code and Codex records on this computer. Leave out company, project and people's names.
```

Your assistant downloads the project temporarily, leaves your recap in a `claude-codex-recap` folder where you are working, and deletes the download. It works with only one of the two tools. The scripts only read your records and never go online. Your assistant reads short chat titles and folder names to group them by subject. Claude Code may delete records after 30 days by default, so the recap shows the dates it really covers. Tested on macOS only so far.

Bu proje Anthropic ya da OpenAI ile bağlantılı değildir. Not affiliated with Anthropic or OpenAI.

## Lisans

Kod MIT, yazı tipleri SIL Open Font License 1.1 ile lisanslıdır.
