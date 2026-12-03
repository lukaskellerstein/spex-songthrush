from songthrush_common.config import Settings as CommonSettings


class Settings(CommonSettings):
    service_name: str = "messages"
    email_sender: str = "file"  # AD-9; only the file implementation exists
    sms_sender: str = "file"  # the same
    outbox_dir: str = "/outbox"
    email_from: str = "Songthrush <noreply@songthrush.localhost>"
