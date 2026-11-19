# Taratura del dosaggio

Valori e misure di **questo** impianto: vasca da 60 L, vasi olandesi, bottiglie diluite (pH Down circa 1:11). Su un altro impianto sono un punto di partenza, non un risultato.

## Parametri PID in uso

| Parametro | pH | EC |
|---|---|---|
| Kp | 20 ml per unità di pH | 100 ml per mS/cm |
| Dose massima per ciclo | 8 ml | 37 ml |
| Dose massima all'ora | 24 ml | 110 ml |
| Durata minima della dose | 4 s | 15 s |
| Lockout per cicli inefficaci | 6 h | 6 h |

Stanno in `config/pid_config.json` e si cambiano dalla scheda Dosing, tranne `lockout_ineffective_sec`, che richiede di modificare il file e riavviare l'app. I default nel codice sono molto più bassi: con questo impianto davano dosi troppo piccole per essere misurate.

## Effetto misurato (01/11/2026)

| Dose | Effetto per ml |
|---|---|
| pH Down, a fine `MIXING` | 0,008–0,010 pH |
| pH Down, dopo l'irrigazione successiva | 0,006–0,007 pH |
| Nutrienti | circa 0,0013 mS/cm |

## Da tenere presente

- **Vasi olandesi**: ogni irrigazione mescola la vasca con l'acqua rimasta sul fondo dei vasi. Dopo un cambio soluzione, per un po' ogni irrigazione alza il pH e abbassa l'EC.
- **Ricircolo acceso**: sposta le letture entro un minuto (pH +0,035, EC −0,006). Vanno confrontate solo letture con la pompa nello stesso stato; per questo `MIXING` ferma la pompa nell'ultimo minuto.
- **Acido puro versato a mano**: 1 cc vale circa 11 ml della bottiglia. 20–30 cc hanno portato la vasca da pH 6,1 a 4,1, e non c'è una pompa per rialzarlo.
- **Batteria**: ogni `MIXING` tiene il ricircolo acceso 5 minuti a 3–5 A. Il 01/11/2026, con 36 cicli, la carica è scesa dal 92% all'83%.
