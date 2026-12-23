from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from music_mcp.confirmation import confirm, Declined
from music_mcp.session import profile_lock
from music_mcp.windows import browser_installed


class WindowsTests(unittest.TestCase):
    def test_lock_login_and_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'chrome').mkdir()
            with profile_lock(root,'chrome',login=True):
                with self.assertRaisesRegex(RuntimeError,'LOGIN_IN_PROGRESS'):
                    with profile_lock(root,'chrome'):
                        self.fail()
            with profile_lock(root,'chrome') as marker:
                self.assertFalse(marker.exists())

    def test_windows_browser(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ',{'LOCALAPPDATA':tmp},clear=True):
            exe=Path(tmp)/'Microsoft/Edge/Application/msedge.exe'
            exe.parent.mkdir(parents=True)
            exe.touch()
            self.assertTrue(browser_installed('msedge'))
            self.assertFalse(browser_installed('chrome'))

    def test_windows_requires_explicit_yes(self):
        data=dict(action='remove',old_name='歌曲',playlist_id='p.test',storefront='cn',
                  before_count=1,after_count=0,changes=[])
        for answer,expected in [('yes',True),('no',Declined.CANCELLED),('',Declined.UNAVAILABLE)]:
            with patch('sys.platform','win32'),patch('subprocess.run',return_value=Mock(returncode=0,stdout=answer)):
                self.assertIs(confirm(data),expected)
