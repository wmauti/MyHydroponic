# Derivato da DFRobot_PH.py di DFRobot (https://github.com/DFRobot/DFRobot_PH,
# python/raspberrypi/DFRobot_PH.py). Licenza MIT, Copyright (c) DFRobot Co.Ltd.
import time
import math

_DEFAULT_NEUTRAL_VOLTAGE = 1500.0
_DEFAULT_ACID_VOLTAGE    = 2032.44


class DFRobot_PH():
    """
    Driver sensore pH analogico DFRobot.

    Usa attributi di istanza per i valori di calibrazione,
    così più istanze sono indipendenti (fix bug #11).
    Aggiunge validazione NaN/inf in read_PH() (fix bug #12).
    """

    def __init__(self, phdata_path='phdata.txt'):
        self._neutralVoltage = _DEFAULT_NEUTRAL_VOLTAGE
        self._acidVoltage    = _DEFAULT_ACID_VOLTAGE
        # Path del file di calibrazione: iniettato da main.py (cartella config/).
        # Default 'phdata.txt' (CWD) per retrocompatibilità / uso standalone.
        self._path           = phdata_path

    def begin(self):
        """Carica i dati di calibrazione da phdata.txt."""
        try:
            with open(self._path, 'r') as f:
                neutralVoltageLine = f.readline().strip()
                self._neutralVoltage = float(neutralVoltageLine.split('=', 1)[1])

                acidVoltageLine = f.readline().strip()
                self._acidVoltage = float(acidVoltageLine.split('=', 1)[1])

        except (FileNotFoundError, PermissionError, ValueError, IndexError) as e:
            print(f"[pH] phdata.txt invalido ({e}), uso default "
                  f"neutralVoltage={self._neutralVoltage}, acidVoltage={self._acidVoltage}")

    def read_PH(self, voltage, temperature):
        """
        Converte la tensione in valore pH con compensazione termica.

        Ritorna float('nan') se la tensione è invalida o la calibrazione
        è degenere (neutralVoltage == acidVoltage).
        """
        # Validazione input (fix bug #12)
        if voltage is None or (isinstance(voltage, float) and (math.isnan(voltage) or math.isinf(voltage))):
            print(f"[pH] read_PH: tensione non valida ({voltage}), ritorno NaN")
            return float('nan')

        denom = (self._neutralVoltage - 1500.0) / 3.0 - (self._acidVoltage - 1500.0) / 3.0
        if abs(denom) < 1e-6:
            print("[pH] read_PH: calibrazione degenere (neutralVoltage ≈ acidVoltage), ritorno NaN")
            return float('nan')

        slope     = (7.0 - 4.0) / denom
        intercept = 7.0 - slope * (self._neutralVoltage - 1500.0) / 3.0
        _phValue  = slope * (voltage - 1500.0) / 3.0 + intercept
        _phValue  = round(_phValue, 2)
        return _phValue

    def calibration(self, voltage):
        """Calibra con la soluzione tampone (pH 7.0 o pH 4.0)."""
        if 1322 < voltage < 1678:
            print(">>>Buffer Solution:7.0")
            try:
                with open(self._path, 'r') as f:
                    flist = f.readlines()
                # Assicura almeno 2 righe
                while len(flist) < 2:
                    flist.append('')
                with open(self._path, 'w') as f:
                    flist[0] = 'neutralVoltage=' + str(voltage) + '\n'
                    f.writelines(flist)
                self._neutralVoltage = float(voltage)
                print(">>>PH:7.0 Calibration completed, Please enter Ctrl+C exit calibration in 5 seconds")
                time.sleep(5.0)
            except (FileNotFoundError, PermissionError, IndexError) as e:
                print(f"[pH] calibrazione 7.0 fallita ({e})")

        elif 1854 < voltage < 2210:
            print(">>>Buffer Solution:4.0")
            try:
                with open(self._path, 'r') as f:
                    flist = f.readlines()
                while len(flist) < 2:
                    flist.append('')
                with open(self._path, 'w') as f:
                    flist[1] = 'acidVoltage=' + str(voltage) + '\n'
                    f.writelines(flist)
                self._acidVoltage = float(voltage)
                print(">>>PH:4.0 Calibration completed, Please enter Ctrl+C exit calibration in 5 seconds")
                time.sleep(5.0)
            except (FileNotFoundError, PermissionError, IndexError) as e:
                print(f"[pH] calibrazione 4.0 fallita ({e})")

        else:
            print(">>>Buffer Solution Error Try Again<<<")

    def reset(self):
        """Reimposta i valori di calibrazione ai default."""
        self._neutralVoltage = _DEFAULT_NEUTRAL_VOLTAGE
        self._acidVoltage    = _DEFAULT_ACID_VOLTAGE
        try:
            with open(self._path, 'r') as f:
                flist = f.readlines()
            while len(flist) < 2:
                flist.append('')
            with open(self._path, 'w') as f:
                flist[0] = 'neutralVoltage=' + str(self._neutralVoltage) + '\n'
                flist[1] = 'acidVoltage='    + str(self._acidVoltage)    + '\n'
                f.writelines(flist)
            print(">>>Reset to default parameters<<<")
        except (FileNotFoundError, PermissionError, IndexError) as e:
            print(f"[pH] reset: ricreo phdata.txt da zero ({e})")
            try:
                with open(self._path, 'w') as f:
                    f.write('neutralVoltage=' + str(self._neutralVoltage) + '\n')
                    f.write('acidVoltage='    + str(self._acidVoltage)    + '\n')
                print(">>>Reset to default parameters<<<")
            except (PermissionError, OSError) as e2:
                print(f"[pH] reset fallito, impossibile scrivere phdata.txt ({e2})")
