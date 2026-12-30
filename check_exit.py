"""Run each Qt exit path in a separate process. No network or actual media."""
import os, subprocess, sys, tempfile
from pathlib import Path

if len(sys.argv)==1:
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen', XDG_DATA_HOME=d, XDG_CONFIG_HOME=d)
        for case in ('close', 'tray', 'refuse', 'active'):
            subprocess.run([sys.executable,__file__,case],env=env,check=True,timeout=12)
            print('Exit test OK:',case)
else:
    from PyQt6.QtWidgets import QApplication, QMessageBox
    from PyQt6.QtCore import QTimer
    import main
    original = QApplication.exec
    mode = sys.argv[1]
    def run():
        w = next(w for w in QApplication.topLevelWidgets() if hasattr(w,'quit_action'))
        def click():
            if mode == 'close':
                w.close()
                return
            w.hide()
            if mode == 'active':
                w.job = main.Job([sys.executable,'-c','import time;time.sleep(10)'])
                w.job.toggle()
                w.timer.start(80)
                QMessageBox.question = lambda *_: QMessageBox.StandardButton.Yes
            elif mode == 'refuse':
                w.pending.append(None)
                QMessageBox.question = lambda *_: QMessageBox.StandardButton.No
                w.quit_action.trigger()
                assert not w.closing and w.pending
                w.pending.clear()
            w.quit_action.trigger()
        QTimer.singleShot(0,click)
        result = original()
        assert w.closing and w.job is None and not w.tray.isVisible()
        return result
    QApplication.exec = staticmethod(run)
    sys.exit(main.main())
