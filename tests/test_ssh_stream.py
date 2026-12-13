from vozlab.remote import SSHRemote


def test_collect_waits_for_stdout_eof_after_early_exit_status():
    """Regression reproduced with AC701 OpenSSH: exit-status may precede EOF."""
    class Channel:
        def __init__(self):
            self.parts = [b"first", b"last"]
            self.polls = 0
            self.eof_received = False
            self.closed = False

        def recv_ready(self):
            self.polls += 1
            if self.polls > 5:
                return bool(self.parts)
            return len(self.parts) == 2

        def recv(self, size):
            data = self.parts.pop(0)
            if not self.parts:
                self.eof_received = True
            return data

        def recv_stderr_ready(self):
            return False

        def exit_status_ready(self):
            return True  # deliberately before the second stdout packet

        def recv_exit_status(self):
            return 0

        def close(self):
            self.closed = True

    remote = SSHRemote(None, None)
    channel = Channel()
    assert remote._collect(channel, timeout=2) == b"firstlast"
    assert channel.closed
