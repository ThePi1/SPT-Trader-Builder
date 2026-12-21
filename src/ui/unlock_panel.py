"""For an Assort unlock reward in the Quests tab: what the open trader assort says about the reward's preview,
and buttons to fill the preview from an offer or bring it up to date."""

from PySide6.QtWidgets import QComboBox, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

TONES = {"ok": "#2e7d32", "note": "#808080", "warn": "#b9770e"}


class UnlockOfferPanel(QGroupBox):
	"""state: (tone, message, offer id or None, differs) from schema.assort.unlock_state. offers: [(offer id, text)] of the open
	assort. on_fill(offer id) copies that offer into the preview; on_update(offer id) brings the preview in line with the offer
	the reward belongs to."""

	def __init__(self, state, offers, on_fill, on_update, parent=None):
		super().__init__("Trader offer", parent)
		layout = QVBoxLayout(self)
		self.status = QLabel()
		self.status.setWordWrap(True)
		layout.addWidget(self.status)
		self.offer_id = None
		row = QHBoxLayout()
		self.combo = QComboBox()
		for offer, text in offers:
			self.combo.addItem(text, offer)
		self.fillButton = QPushButton("Use this offer's item")
		self.fillButton.setToolTip("Copy the offer's item and mods, trader level and trader into the preview")
		self.fillButton.setEnabled(bool(offers))
		self.fillButton.clicked.connect(lambda _checked=False: on_fill(self.combo.currentData()))
		self.updateButton = QPushButton("Update preview")
		self.updateButton.setToolTip("Copies the assort definition into the quest definition, which shows up in the client's quest reward preview.")
		self.updateButton.clicked.connect(lambda _checked=False: on_update(self.offer_id))
		row.addWidget(self.combo, 1)
		row.addWidget(self.fillButton)
		row.addWidget(self.updateButton)
		layout.addLayout(row)
		# (shown only now it has a parent: a widget with no parent that is shown opens as a window of its own)
		self.set_state(state)

	def set_state(self, state):
		"""Show what the assort says now (the preview was edited)."""
		tone, message, self.offer_id, differs = state
		self.status.setText(message)
		self.status.setStyleSheet(f"color: {TONES.get(tone, TONES['note'])};")
		self.updateButton.setVisible(bool(differs) and self.offer_id is not None)
