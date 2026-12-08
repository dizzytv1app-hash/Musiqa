from services.base import Platform


class YouTube(Platform):
    name = "youtube"
    title = "YouTube"
    domains = ("youtube.com", "youtu.be", "youtube-nocookie.com")
