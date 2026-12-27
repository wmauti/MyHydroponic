# Taratura del dosaggio

Valori e misure di **questo** impianto: vasca da 60 L, vasi olandesi, bottiglie diluite (pH Down circa 1:11). Su un altro impianto sono un punto di partenza, non un risultato.

## Parametri PID in uso

| Parametro | pH | EC |
|---|---|---|
| Kp | 20 ml per unità di pH | 160 ml per mS/cm |
| Dose massima per ciclo | 8 ml | 148 ml (2 minuti di pompa) |
| Dose massima all'ora | 24 ml | 148 ml |
| Durata minima della dose | 4 s | 15 s |
| Durata massima della dose | 30 s | 120 s |
| Lockout per cicli inefficaci | 6 h | 6 h |

Stanno in `config/pid_config.json` e si cambiano dalla pagina Taratura, tranne `lockout_ineffective_sec`, che richiede di modificare il file e riavviare l'app. I default nel codice sono molto più bassi: con questo impianto davano dosi troppo piccole per essere misurate.

La pompa dei nutrienti va a impulsi: oltre 30 s di pompa la dose si spezza in impulsi da 30 s con 30 s di pausa (`nutrient_pulse_sec` e `nutrient_pause_sec` in `config.json`). Conta solo il tempo a pompa accesa, sia per la dose sia per la bottiglia.

## Effetto misurato (01/11/2026)

| Dose | Effetto per ml |
|---|---|
| pH Down, a fine `MIXING` | 0,008–0,010 pH |
| pH Down, dopo l'irrigazione successiva | 0,006–0,007 pH |
| Nutrienti | circa 0,0013 mS/cm |

Il 26/12/2026 i nutrienti hanno reso circa 0,0010–0,0011 mS/cm per ml (due dosi da 37 ml: +0,036 e +0,040; una da 148 ml a impulsi: +0,156), l'80% del valore qui sopra. Portata della pompa sotto i 74 ml/min o soluzione più diluita: non misurato. Durante la dose la sonda sale molto più del vero (1,61 contro 0,95 a vasca mescolata): vale solo la lettura a fine `MIXING`.

## Da tenere presente

- **Vasi olandesi**: ogni irrigazione mescola la vasca con l'acqua rimasta sul fondo dei vasi. Dopo un cambio soluzione, per un po' ogni irrigazione alza il pH e abbassa l'EC.
- **Ricircolo acceso**: sposta le letture entro un minuto (pH +0,035, EC −0,006). Vanno confrontate solo letture con la pompa nello stesso stato; per questo `MIXING` ferma la pompa nell'ultimo minuto.
- **Acido puro versato a mano**: 1 cc vale circa 11 ml della bottiglia. 20–30 cc hanno portato la vasca da pH 6,1 a 4,1, e non c'è una pompa per rialzarlo.
- **Batteria**: ogni `MIXING` tiene il ricircolo acceso 5 minuti a 3–5 A. Il 01/11/2026, con 36 cicli, la carica è scesa dal 92% all'83%.
