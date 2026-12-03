from songthrush_common.config import Settings as CommonSettings


class Settings(CommonSettings):
    service_name: str = "school"
    # Asked for a family's data when its parent downloads it.
    identity_url: str = "http://identity:8000"
    billing_url: str = "http://billing:8000"
    messages_url: str = "http://messages:8000"
