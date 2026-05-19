class ScanItem:
    """A single compliance check result for one KVKK article."""

    def __init__(
        self,
        id=None,
        scan_id=None,
        category=None,
        item_key=None,
        item_label=None,
        status=0,
        durum=None,
        kanit=None,
        guvenskor=None,
        notlar=None,
    ):
        self.id = id
        self.scan_id = scan_id
        self.category = category
        self.item_key = item_key
        self.item_label = item_label
        self.status = status        # 1 = met (TAM/KISMI), 0 = not met
        self.durum = durum          # TAM | KISMI | EKSIK | GECERSIZ | BELIRSIZ
        self.kanit = kanit          # evidence snippet
        self.guvenskor = guvenskor  # 0.0–1.0
        self.notlar = notlar        # human-readable notes

    def to_dict(self):
        return {
            "id": self.id,
            "scan_id": self.scan_id,
            "category": self.category,
            "item_key": self.item_key,
            "item_label": self.item_label,
            "status": self.status,
            "durum": self.durum,
            "kanit": self.kanit,
            "guvenskor": self.guvenskor,
            "notlar": self.notlar,
        }
