# Frontend (`assets/app.js`, single file)

All tabs are pre-built in the DOM at load; "is this tab visible?" is `tab.classList.contains('active')`, not DOM presence. Two consequences the code is careful about:
- Don't refetch/redraw for hidden tabs. Charts on hidden tabs set `_pendingUpdate` and flush on `switchTab`; socket handlers gate on the active tab.
- Config inputs are populated only on tab entry. The 7s `reconcileSystemState()` tick updates **status text only**, never input values — otherwise it overwrites what the user is typing. Card renderers (liquids, PID) update in-place and only full-rebuild when a `_*CardsStale` flag is set (after a server-confirmed save).

**Telefono (≤600px, o orizzontale con altezza ≤480px)**: vista a sé nello stesso DOM, solo CSS in fondo a `style.css`. Stato e STOP ALL fissi in alto, navigazione fissa in basso (voce `Grafici` solo telefono, periodi sopra la barra); `body[data-view]`, impostato da `switchTab`, decide cosa resta a schermo. Scopo: controllo e comandi con una mano; la taratura resta sul laptop.

`changelog.md` documents past UI bugs and their fixes in detail — useful context before touching dosing/FSM display logic.
