---
name: preferenze-luci
description: Gestire le preferenze di illuminazione dell'utente (colori, luminosità, orari) con le luci Home Assistant per area.
---

# Preferenze luci

## Quando usarla
L'utente chiede di impostare colori o luminosità delle luci, anche in modo ricorrente.

## Procedura
1. Identifica l'area (es. "sala", "studio"). Se non è chiara, chiedi quale area Home Assistant usare.
2. Traduci il colore in RGB usando il glossario qui sotto. Se il colore non è nel glossario, scegli un valore ragionevole e dillo all'utente.
3. Per un'azione immediata: usa ha_set_light_area.
4. Per un'azione ricorrente: crea una pianificazione di tipo "tool" con contenuto "ha_set_light_area".
5. Spegnere le luci (ha_turn_off_area) richiede approvazione: il tool risponde "in_attesa_di_approvazione" e l'utente deve confermare con /approva.

## Glossario colori
- blu profondo → [0, 0, 139]
- blu notte → [25, 25, 112]
- arancio caldo → [255, 140, 0]
- bianco caldo → [255, 214, 170]
