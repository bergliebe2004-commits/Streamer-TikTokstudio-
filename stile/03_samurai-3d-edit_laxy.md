# Stil-Vorlage 03: „Samurai“-3D-Edit (@laxy.wz)

Quelle: https://vm.tiktok.com/ZGd4v5FJW/ · 20 s · 1,6 Mio. Aufrufe · 308.000 Likes
Sound: „original sound – Laxy“ (eigener Sound)
Format: **Breitbild ca. 2,2:1** (1260×576, 24 fps)
**Besonderheit:** Kein Film-Material. Der Creator hat alle Szenen selbst in **Blender** gebaut (Kleidung und Wind mit Marvelous Designer) und in **After Effects** geschnitten.

## Ablauf

| Zeit | Was passiert | Edit-Technik |
|---|---|---|
| 0–3,5 | Nahaufnahme Katana-Griff vor Blumenfeld, kühl-blau entsättigt. Schrift „TURN STYLE“ klein links, dazu dünne **HUD-Linien/Raster**, die sich aufbauen | Ruhiger Hook, sehr langsame Kamerafahrt, Musik leise (−16 dB) |
| 3,5–3,7 | Bild zerläuft nach unten | **Pixel-Sort-/Datamosh-Glitch** als Übergang |
| 3,75 | Samurai klein im Dunkeln, blau | **Drop:** Ton springt auf −6 dB |
| 4,0–7,3 | Rechts oben ein **roter Kreis** mit japanischen Schriftzeichen (繁花落岸), die Zeichen erscheinen nacheinander. Szenenwechsel: Pagode/Berge, dann Kirschbaum | Asiatische Typo-Elemente als Grafik, Schnitt ca. alle 1 s |
| 7,5 | Kamera reißt seitlich weg | **Whip-Pan mit Motion-Blur** |
| 7,75–11,2 | Nahaufnahmen: Samurai in Blüten, Hände ziehen das Schwert, fliegende Blätter | Rosa/lila Farbwelt, Schnitte auf Beats |
| 11,25 | Bild zerfällt in Rechtecke auf hellgrauem Papier-Hintergrund | **Collage-/Grid-Übergang** |
| 11,5–13,3 | Grafik-Layout: Schwarz-Weiß-Kacheln, rotes Schriftzeichen (奇襲 = „Überraschungsangriff“), dünne Linien und Mini-Beschriftungen, Papier-Rauschen | **Poster-/Editorial-Design** als Zwischenkarte |
| 13,4 | Block-Glitch, dann Schnitt | Lauter Akzent (−5 dB) |
| 13,5–15,2 | Schwert wird gezogen (Regen), dann Samurai im Feld mit wehender Kleidung | Raster-Overlay blitzt kurz auf |
| 15,25–20,5 | Fast schwarz, kleine weiße Schreibschrift mittig (Signatur), Ton blendet aus | **Outro-Signatur** |

## Die Regeln dahinter

1. **Design statt Effekt-Gewitter:** Grafische Elemente (HUD-Linien, Raster, roter Kreis, japanische Schriftzeichen, Mini-Labels) machen den Look. Die Grafiken sind klein und dünn und wirken edel.
2. **Drei Farbwelten nacheinander:**
   - kaltes Blau
   - Rosa-Kirschblüte
   - Schwarz-Weiß mit Rot
   - Rot ist die einzige Akzentfarbe.
3. **Übergänge sind das Highlight:** Pixel-Sort-Glitch, Whip-Pan, Kachel-Collage, Block-Glitch. Jeder Szenenwechsel ist ein anderer Übergang.
4. **Aufbau wie bei 01 und 02:** ruhiger Anfang, Drop bei ca. 3,75 s, Beat-Schnitte, eine grafische Pause, ein letzter Akzent, dann ein dunkles Outro.
5. **Kurz:** Nur 15 s Bild, danach 5 s Schwarz mit Signatur.
6. **Caption:** erklärt, wie es gemacht wurde (Blender/AE), wirkt bescheiden („im not a 3D artist really“) und nennt die Inspiration.

## Was davon ich mit ffmpeg umsetzen kann

- Ohne Probleme:
  - HUD-Linien, Raster, roter Kreis, Schriftzeichen
  - Kachel-Collage, Whip-Pan mit Blur
  - Block-Glitch, Farblooks, Signatur
- Nur angenähert: der echte Pixel-Sort-Glitch. Das ist ein After-Effects-Plugin-Look. Ich kann ihn mit Verschmieren und Verschieben nachbauen, aber nicht 1:1.
- Die 3D-Szenen selbst kann ich nicht bauen, die brauchen Blender.
