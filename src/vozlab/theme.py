"""RoboControl Minimalist Smart-Home Theme (Graphite Dark / Pure Pearl Light).
Inspired by Apple Home & Linear: neutral graphite surfaces, generous radii,
calm cobalt & mint accents, and clean sans-serif hierarchy.
Offline-only, zero external web fonts or remote assets.
"""

DARK_STYLE = """
QMainWindow, QDialog {
    background: #0E1013;
    color: #F4F6F9;
}
QWidget {
    font-family: 'Segoe UI Variable', 'Segoe UI', 'Noto Sans', sans-serif;
    font-size: 13px;
    color: #F4F6F9;
}
QLabel {
    background: transparent;
}
QLabel#Brand {
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.5px;
    color: #FFFFFF;
}
QLabel#BrandSub {
    font-size: 11px;
    font-weight: 600;
    color: #8B93A1;
}
QLabel#SideNote {
    color: #6B7280;
    font-size: 11px;
}
QLabel#SideSection {
    color: #6B7280;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.9px;
    padding-left: 10px;
}
QLabel#PageTitle {
    font-size: 20px;
    font-weight: 750;
    letter-spacing: -0.4px;
    color: #FFFFFF;
}
QLabel#CardTitle {
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.2px;
    color: #F4F6F9;
}
QLabel#StepTitle {
    font-size: 13px;
    font-weight: 700;
    color: #F4F6F9;
}
QLabel#StepNum {
    font-size: 11px;
    font-weight: 700;
    color: #60A5FA;
    background: #172338;
    border: 1px solid #243B63;
    border-radius: 6px;
    padding: 2px 8px;
}
QLabel#Muted {
    color: #9CA3AF;
    font-size: 12px;
}
QLabel#Mono {
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    color: #9CA3AF;
    font-size: 11px;
}
QLabel#MonoPill {
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    color: #D1D5DB;
    background: #111318;
    border: 1px solid #2A2E38;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}
QLabel#Eyebrow {
    color: #60A5FA;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}
QLabel#DeckEyebrow {
    color: #8B93A1;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.4px;
}
QLabel#Badge {
    background: #122620;
    color: #34D399;
    border: 1px solid #1D4B3C;
    border-radius: 12px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#StatPill {
    background: #1C1F26;
    color: #E5E7EB;
    border: 1px solid #2B303B;
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#StatPillMint {
    background: #122620;
    color: #34D399;
    border: 1px solid #1D4B3C;
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 700;
}
QLabel#Notice {
    color: #FBBF24;
    font-weight: 600;
    font-size: 12px;
}
QLabel#DetailName {
    font-size: 16px;
    font-weight: 750;
    color: #FFFFFF;
    letter-spacing: -0.2px;
}
QFrame#Sidebar {
    background: #13151A;
    border-right: 1px solid #22252D;
}
QFrame#Card {
    background: #17191F;
    border: 1px solid #262A33;
    border-radius: 12px;
}
QFrame#Detail {
    background: #17191F;
    border: 1px solid #262A33;
    border-radius: 12px;
}
QFrame#SubDeck {
    background: #1C1F26;
    border: 1px solid #2A2E38;
    border-radius: 10px;
}
QFrame#TabBar {
    background: #111318;
    border: 1px solid #242832;
    border-radius: 10px;
}
QFrame#NoticeCard {
    background: #241D12;
    border: 1px solid #594318;
    border-radius: 10px;
}
QFrame#HealthyCard {
    background: #11231D;
    border: 1px solid #1D4B3C;
    border-radius: 10px;
}
QPushButton {
    background: #22262F;
    border: 1px solid #323744;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    color: #F3F4F6;
    min-height: 18px;
}
QPushButton:hover {
    background: #2B303B;
    border-color: #4B5563;
}
QPushButton:pressed {
    background: #1A1D24;
}
QPushButton:focus {
    border: 1px solid #60A5FA;
}
QPushButton:disabled {
    color: #5C6370;
    background: #16181E;
    border-color: #22262E;
}
QPushButton#Primary {
    background: #3B82F6;
    border: 1px solid #4F8CFF;
    color: #FFFFFF;
    font-weight: 700;
    border-radius: 9px;
    padding: 7px 14px;
}
QPushButton#Primary:hover {
    background: #4F8CFF;
    border-color: #60A5FA;
}
QPushButton#Primary:pressed {
    background: #2563EB;
}
QPushButton#Primary:disabled {
    color: #6B7280;
    background: #1E222B;
    border-color: #2B303B;
}
QPushButton#HeroPrimary {
    background: #3B82F6;
    border: 1px solid #4F8CFF;
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 700;
    border-radius: 10px;
    padding: 10px 16px;
    min-height: 22px;
}
QPushButton#HeroPrimary:hover {
    background: #4F8CFF;
}
QPushButton#HeroPrimary:pressed {
    background: #2563EB;
}
QPushButton#HeroPrimary:disabled {
    color: #6B7280;
    background: #1E222B;
    border-color: #2B303B;
}
QPushButton#Accent {
    background: #122620;
    border: 1px solid #1E5442;
    color: #34D399;
    font-weight: 650;
    border-radius: 9px;
}
QPushButton#Accent:hover {
    background: #17332A;
    border-color: #34D399;
    color: #6EE7B7;
}
QPushButton#Accent:disabled {
    color: #4B5563;
    background: #16181E;
    border-color: #22262E;
}
QPushButton#Quiet {
    background: transparent;
    border: 1px solid transparent;
    color: #60A5FA;
    padding: 5px 9px;
    font-weight: 600;
    border-radius: 7px;
}
QPushButton#Quiet:hover {
    background: #1C2433;
    border-color: #2A3A54;
    color: #93C5FD;
}
QPushButton#Quiet:disabled {
    color: #4B5563;
    background: transparent;
    border-color: transparent;
}
QPushButton#Nav {
    background: transparent;
    color: #9CA3AF;
    border: 1px solid transparent;
    border-radius: 9px;
    text-align: left;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#Nav:hover {
    background: #1C1F26;
    color: #F4F6F9;
}
QPushButton#Nav:checked {
    background: #222630;
    border: 1px solid #323846;
    color: #FFFFFF;
    font-weight: 700;
}
QPushButton#Nav:disabled {
    color: #4B5563;
}
QPushButton#PackNav {
    background: #182132;
    color: #93C5FD;
    border: 1px solid #263B5E;
    border-radius: 9px;
    text-align: left;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 650;
}
QPushButton#PackNav:hover {
    background: #1E2C45;
    border-color: #3B82F6;
    color: #FFFFFF;
}
QPushButton#TabSeg {
    background: transparent;
    color: #9CA3AF;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 650;
    min-height: 18px;
}
QPushButton#TabSeg:hover {
    color: #F4F6F9;
    background: #191C23;
}
QPushButton#TabSeg:checked {
    background: #262B36;
    color: #FFFFFF;
    border: 1px solid #383F4E;
    font-weight: 700;
}
QPushButton#Chip {
    background: #1A1D24;
    color: #9CA3AF;
    border: 1px solid #2A2E38;
    border-radius: 13px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
    min-height: 14px;
}
QPushButton#Chip:hover {
    background: #232730;
    color: #F3F4F6;
    border-color: #3D4452;
}
QPushButton#Chip:checked {
    background: #1B2942;
    color: #60A5FA;
    border: 1px solid #3B82F6;
    font-weight: 700;
}
QPushButton#Seg {
    background: #161920;
    color: #9CA3AF;
    border: 1px solid #2A2E38;
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 600;
    min-height: 18px;
}
QPushButton#Seg:hover {
    background: #222630;
    color: #F4F6F9;
    border-color: #3F4654;
}
QPushButton#Seg:checked {
    background: #1B2B47;
    color: #93C5FD;
    border: 1px solid #3B82F6;
    font-weight: 700;
}
QPushButton#Seg:disabled {
    color: #4B5563;
    background: #13151B;
    border-color: #20232B;
}
QPushButton#DPad {
    background: #20242D;
    color: #F4F6F9;
    border: 1px solid #323846;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12px;
    font-weight: 700;
    min-height: 26px;
}
QPushButton#DPad:hover {
    background: #2B313E;
    border-color: #60A5FA;
    color: #FFFFFF;
}
QPushButton#DPad:pressed, QPushButton#DPad[keyHeld="true"] {
    background: #2563EB;
    border-color: #60A5FA;
    color: #FFFFFF;
}
QPushButton#DPadStop {
    background: #2B161B;
    color: #FCA5A5;
    border: 1px solid #692734;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12px;
    font-weight: 800;
    min-height: 26px;
}
QPushButton#DPadStop:hover, QPushButton#DPadStop:pressed, QPushButton#DPadStop[keyHeld="true"] {
    background: #DC2626;
    border-color: #F87171;
    color: #FFFFFF;
}
QLabel#KpiValue {
    font-size: 17px;
    font-weight: 800;
    color: #FFFFFF;
}
QLabel#KpiUnit {
    font-size: 10px;
    font-weight: 600;
    color: #8B93A1;
}
QLineEdit, QComboBox {
    background: #111318;
    border: 1px solid #2D323E;
    border-radius: 8px;
    min-height: 22px;
    padding: 6px 11px;
    color: #F4F6F9;
    selection-background-color: #3B82F6;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #60A5FA;
    background: #151820;
}
QLineEdit:disabled {
    background: #15171D;
    color: #6B7280;
}
QComboBox {
    padding-right: 32px;
    combobox-popup: 0;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
}
QComboBox::down-arrow {
    image: none;
}
QComboBox QAbstractItemView {
    background: #1C1F26;
    color: #F4F6F9;
    border: 1px solid #323846;
    border-radius: 8px;
    padding: 4px;
    outline: none;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}
QComboBox QAbstractItemView::item {
    min-height: 30px;
    padding: 4px 10px;
    border-radius: 5px;
}
QTableWidget {
    background: #15181E;
    alternate-background-color: #191C24;
    border: 1px solid #262A33;
    border-radius: 10px;
    gridline-color: #22262E;
    selection-background-color: #1D3153;
    selection-color: #FFFFFF;
}
QTableWidget::item {
    padding: 4px 10px;
    border-bottom: 1px solid #1F232B;
}
QTableWidget::item:selected {
    background: #1D3153;
    color: #FFFFFF;
}
QTableWidget::item:focus {
    border: 1px solid #60A5FA;
}
QHeaderView::section {
    background: #1B1E26;
    color: #9CA3AF;
    border: none;
    border-bottom: 1px solid #2A2E38;
    padding: 7px 8px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.3px;
}
QTableCornerButton::section {
    background: #1B1E26;
    border: none;
}
QCheckBox {
    spacing: 8px;
    padding: 3px 0;
    color: #E5E7EB;
    font-size: 12px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #4B5563;
    background: #111318;
}
QCheckBox::indicator:checked {
    background: #3B82F6;
    border-color: #60A5FA;
}
QCheckBox:disabled {
    color: #6B7280;
}
QListWidget {
    border: 1px solid #262A33;
    border-radius: 10px;
    background: #15181E;
    color: #F4F6F9;
}
QListWidget::item {
    padding: 11px 12px;
    border-bottom: 1px solid #1F232B;
}
QListWidget::item:selected {
    background: #1D3153;
    color: #FFFFFF;
    border-left: 3px solid #60A5FA;
}
QProgressBar {
    border: none;
    background: #22262F;
    border-radius: 3px;
    height: 4px;
    text-align: center;
}
QProgressBar::chunk {
    background: #3B82F6;
    border-radius: 3px;
}
QSlider::groove:horizontal {
    background: #2A2F3B;
    height: 4px;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #3B82F6;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #FFFFFF;
    border: 2px solid #3B82F6;
    width: 12px;
    margin: -5px 0;
    border-radius: 6px;
}
QTextBrowser {
    background: #15181E;
    color: #F4F6F9;
    border: 1px solid #262A33;
    border-radius: 10px;
    padding: 12px;
}
QSplitter::handle {
    background: transparent;
    width: 10px;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #323846;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #4B5563;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollArea {
    border: none;
    background: transparent;
}
QToolTip {
    background: #1F232C;
    color: #F4F6F9;
    border: 1px solid #383F4E;
    border-radius: 6px;
    padding: 6px 9px;
}
"""

LIGHT_STYLE = """
QMainWindow, QDialog {
    background: #F5F6F8;
    color: #111318;
}
QWidget {
    font-family: 'Segoe UI Variable', 'Segoe UI', 'Noto Sans', sans-serif;
    font-size: 13px;
    color: #111318;
}
QLabel {
    background: transparent;
}
QLabel#Brand {
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.5px;
    color: #111318;
}
QLabel#BrandSub {
    font-size: 11px;
    font-weight: 600;
    color: #6B7280;
}
QLabel#SideNote {
    color: #6B7280;
    font-size: 11px;
}
QLabel#SideSection {
    color: #6B7280;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.9px;
    padding-left: 10px;
}
QLabel#PageTitle {
    font-size: 20px;
    font-weight: 750;
    letter-spacing: -0.4px;
    color: #111318;
}
QLabel#CardTitle {
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.2px;
    color: #111318;
}
QLabel#StepTitle {
    font-size: 13px;
    font-weight: 700;
    color: #111318;
}
QLabel#StepNum {
    font-size: 11px;
    font-weight: 700;
    color: #2563EB;
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 6px;
    padding: 2px 8px;
}
QLabel#Muted {
    color: #4B5563;
    font-size: 12px;
}
QLabel#Mono {
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    color: #4B5563;
    font-size: 11px;
}
QLabel#MonoPill {
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    color: #1F2937;
    background: #F3F4F6;
    border: 1px solid #D1D5DB;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}
QLabel#Eyebrow {
    color: #2563EB;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}
QLabel#DeckEyebrow {
    color: #6B7280;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.4px;
}
QLabel#Badge {
    background: #ECFDF5;
    color: #059669;
    border: 1px solid #A7F3D0;
    border-radius: 12px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#StatPill {
    background: #F3F4F6;
    color: #1F2937;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#StatPillMint {
    background: #ECFDF5;
    color: #059669;
    border: 1px solid #A7F3D0;
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 700;
}
QLabel#Notice {
    color: #B45309;
    font-weight: 600;
    font-size: 12px;
}
QLabel#DetailName {
    font-size: 16px;
    font-weight: 750;
    color: #111318;
    letter-spacing: -0.2px;
}
QFrame#Sidebar {
    background: #FFFFFF;
    border-right: 1px solid #E5E7EB;
}
QFrame#Card {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 12px;
}
QFrame#Detail {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 12px;
}
QFrame#SubDeck {
    background: #F8F9FB;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}
QFrame#TabBar {
    background: #F3F4F6;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
}
QFrame#NoticeCard {
    background: #FFFBEB;
    border: 1px solid #FDE68A;
    border-radius: 10px;
}
QFrame#HealthyCard {
    background: #ECFDF5;
    border: 1px solid #A7F3D0;
    border-radius: 10px;
}
QPushButton {
    background: #FFFFFF;
    border: 1px solid #D1D5DB;
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    color: #1F2937;
    min-height: 18px;
}
QPushButton:hover {
    background: #F3F4F6;
    border-color: #9CA3AF;
}
QPushButton:pressed {
    background: #E5E7EB;
}
QPushButton:focus {
    border: 1px solid #2563EB;
}
QPushButton:disabled {
    color: #9CA3AF;
    background: #F9FAFB;
    border-color: #E5E7EB;
}
QPushButton#Primary {
    background: #2563EB;
    border: 1px solid #1D4ED8;
    color: #FFFFFF;
    font-weight: 700;
    border-radius: 9px;
    padding: 7px 14px;
}
QPushButton#Primary:hover {
    background: #1D4ED8;
}
QPushButton#Primary:pressed {
    background: #1E40AF;
}
QPushButton#Primary:disabled {
    color: #9CA3AF;
    background: #E5E7EB;
    border-color: #D1D5DB;
}
QPushButton#HeroPrimary {
    background: #2563EB;
    border: 1px solid #1D4ED8;
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 700;
    border-radius: 10px;
    padding: 10px 16px;
    min-height: 22px;
}
QPushButton#HeroPrimary:hover {
    background: #1D4ED8;
}
QPushButton#HeroPrimary:disabled {
    color: #9CA3AF;
    background: #E5E7EB;
    border-color: #D1D5DB;
}
QPushButton#Accent {
    background: #ECFDF5;
    border: 1px solid #6EE7B7;
    color: #059669;
    font-weight: 650;
    border-radius: 9px;
}
QPushButton#Accent:hover {
    background: #D1FAE5;
    border-color: #10B981;
}
QPushButton#Accent:disabled {
    color: #9CA3AF;
    background: #F9FAFB;
    border-color: #E5E7EB;
}
QPushButton#Quiet {
    background: transparent;
    border: 1px solid transparent;
    color: #2563EB;
    padding: 5px 9px;
    font-weight: 600;
    border-radius: 7px;
}
QPushButton#Quiet:hover {
    background: #EFF6FF;
    border-color: #BFDBFE;
}
QPushButton#Quiet:disabled {
    color: #9CA3AF;
    background: transparent;
    border-color: transparent;
}
QPushButton#Nav {
    background: transparent;
    color: #4B5563;
    border: 1px solid transparent;
    border-radius: 9px;
    text-align: left;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#Nav:hover {
    background: #F3F4F6;
    color: #111318;
}
QPushButton#Nav:checked {
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    color: #1D4ED8;
    font-weight: 700;
}
QPushButton#Nav:disabled {
    color: #9CA3AF;
}
QPushButton#PackNav {
    background: #EFF6FF;
    color: #1D4ED8;
    border: 1px solid #BFDBFE;
    border-radius: 9px;
    text-align: left;
    padding: 9px 12px;
    font-size: 13px;
    font-weight: 650;
}
QPushButton#PackNav:hover {
    background: #DBEAFE;
    border-color: #3B82F6;
}
QPushButton#TabSeg {
    background: transparent;
    color: #6B7280;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 650;
    min-height: 18px;
}
QPushButton#TabSeg:hover {
    color: #111318;
    background: #E5E7EB;
}
QPushButton#TabSeg:checked {
    background: #FFFFFF;
    color: #111318;
    border: 1px solid #D1D5DB;
    font-weight: 700;
}
QPushButton#Chip {
    background: #FFFFFF;
    color: #4B5563;
    border: 1px solid #D1D5DB;
    border-radius: 13px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
    min-height: 14px;
}
QPushButton#Chip:hover {
    background: #F3F4F6;
    color: #111318;
}
QPushButton#Chip:checked {
    background: #EFF6FF;
    color: #1D4ED8;
    border: 1px solid #2563EB;
    font-weight: 700;
}
QPushButton#Seg {
    background: #F3F4F6;
    color: #4B5563;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 600;
    min-height: 18px;
}
QPushButton#Seg:hover {
    background: #E5E7EB;
    color: #111318;
}
QPushButton#Seg:checked {
    background: #EFF6FF;
    color: #1D4ED8;
    border: 1px solid #2563EB;
    font-weight: 700;
}
QPushButton#Seg:disabled {
    color: #9CA3AF;
    background: #F9FAFB;
    border-color: #E5E7EB;
}
QPushButton#DPad {
    background: #FFFFFF;
    color: #111318;
    border: 1px solid #D1D5DB;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12px;
    font-weight: 700;
    min-height: 26px;
}
QPushButton#DPad:hover {
    background: #EFF6FF;
    border-color: #2563EB;
    color: #1D4ED8;
}
QPushButton#DPad:pressed, QPushButton#DPad[keyHeld="true"] {
    background: #2563EB;
    border-color: #1D4ED8;
    color: #FFFFFF;
}
QPushButton#DPadStop {
    background: #FEF2F2;
    color: #DC2626;
    border: 1px solid #FECACA;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12px;
    font-weight: 800;
    min-height: 26px;
}
QPushButton#DPadStop:hover, QPushButton#DPadStop:pressed, QPushButton#DPadStop[keyHeld="true"] {
    background: #DC2626;
    border-color: #B91C1C;
    color: #FFFFFF;
}
QLabel#KpiValue {
    font-size: 17px;
    font-weight: 800;
    color: #111318;
}
QLabel#KpiUnit {
    font-size: 10px;
    font-weight: 600;
    color: #6B7280;
}
QLineEdit, QComboBox {
    background: #FFFFFF;
    border: 1px solid #D1D5DB;
    border-radius: 8px;
    min-height: 22px;
    padding: 6px 11px;
    color: #111318;
    selection-background-color: #DBEAFE;
    selection-color: #111318;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #2563EB;
}
QLineEdit:disabled {
    background: #F3F4F6;
    color: #6B7280;
}
QComboBox {
    padding-right: 32px;
    combobox-popup: 0;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    border: none;
}
QComboBox::down-arrow {
    image: none;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    color: #111318;
    border: 1px solid #D1D5DB;
    border-radius: 8px;
    padding: 4px;
    outline: none;
    selection-background-color: #EFF6FF;
    selection-color: #1D4ED8;
}
QComboBox QAbstractItemView::item {
    min-height: 30px;
    padding: 4px 10px;
    border-radius: 5px;
}
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #F9FAFB;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
    gridline-color: #F3F4F6;
    selection-background-color: #EFF6FF;
    selection-color: #111318;
}
QTableWidget::item {
    padding: 4px 10px;
    border-bottom: 1px solid #F3F4F6;
}
QTableWidget::item:selected {
    background: #EFF6FF;
    color: #111318;
}
QTableWidget::item:focus {
    border: 1px solid #2563EB;
}
QHeaderView::section {
    background: #F9FAFB;
    color: #6B7280;
    border: none;
    border-bottom: 1px solid #E5E7EB;
    padding: 7px 8px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.3px;
}
QTableCornerButton::section {
    background: #F9FAFB;
    border: none;
}
QCheckBox {
    spacing: 8px;
    padding: 3px 0;
    color: #1F2937;
    font-size: 12px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #9CA3AF;
    background: #FFFFFF;
}
QCheckBox::indicator:checked {
    background: #2563EB;
    border-color: #2563EB;
}
QCheckBox:disabled {
    color: #9CA3AF;
}
QListWidget {
    border: 1px solid #E5E7EB;
    border-radius: 10px;
    background: #FFFFFF;
    color: #111318;
}
QListWidget::item {
    padding: 11px 12px;
    border-bottom: 1px solid #F3F4F6;
}
QListWidget::item:selected {
    background: #EFF6FF;
    color: #111318;
    border-left: 3px solid #2563EB;
}
QProgressBar {
    border: none;
    background: #E5E7EB;
    border-radius: 3px;
    height: 4px;
    text-align: center;
}
QProgressBar::chunk {
    background: #2563EB;
    border-radius: 3px;
}
QSlider::groove:horizontal {
    background: #D1D5DB;
    height: 4px;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #2563EB;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #FFFFFF;
    border: 2px solid #2563EB;
    width: 12px;
    margin: -5px 0;
    border-radius: 6px;
}
QTextBrowser {
    background: #FFFFFF;
    color: #111318;
    border: 1px solid #E5E7EB;
    border-radius: 10px;
    padding: 12px;
}
QSplitter::handle {
    background: transparent;
    width: 10px;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #D1D5DB;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #9CA3AF;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollArea {
    border: none;
    background: transparent;
}
QToolTip {
    background: #111318;
    color: #F9FAFB;
    border: none;
    border-radius: 6px;
    padding: 6px 9px;
}
"""


def stylesheet(theme="dark"):
    return LIGHT_STYLE if theme == "light" else DARK_STYLE


def set_palette(application, theme):
    from PySide6.QtGui import QPalette, QColor
    palette = QPalette()
    if theme == "light":
        mapping = {
            QPalette.ColorRole.Window: "#F5F6F8",
            QPalette.ColorRole.WindowText: "#111318",
            QPalette.ColorRole.Base: "#FFFFFF",
            QPalette.ColorRole.AlternateBase: "#F9FAFB",
            QPalette.ColorRole.Text: "#111318",
            QPalette.ColorRole.Button: "#FFFFFF",
            QPalette.ColorRole.ButtonText: "#111318",
            QPalette.ColorRole.Highlight: "#EFF6FF",
            QPalette.ColorRole.HighlightedText: "#111318",
            QPalette.ColorRole.ToolTipBase: "#111318",
            QPalette.ColorRole.ToolTipText: "#F9FAFB",
            QPalette.ColorRole.PlaceholderText: "#6B7280",
        }
        disabled = "#9CA3AF"
    else:
        mapping = {
            QPalette.ColorRole.Window: "#0E1013",
            QPalette.ColorRole.WindowText: "#F4F6F9",
            QPalette.ColorRole.Base: "#15181E",
            QPalette.ColorRole.AlternateBase: "#191C24",
            QPalette.ColorRole.Text: "#F4F6F9",
            QPalette.ColorRole.Button: "#22262F",
            QPalette.ColorRole.ButtonText: "#F4F6F9",
            QPalette.ColorRole.Highlight: "#1D3153",
            QPalette.ColorRole.HighlightedText: "#FFFFFF",
            QPalette.ColorRole.ToolTipBase: "#1F232C",
            QPalette.ColorRole.ToolTipText: "#F4F6F9",
            QPalette.ColorRole.PlaceholderText: "#6B7280",
        }
        disabled = "#6B7280"
    for role, color in mapping.items():
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(disabled))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(disabled))
    application.setPalette(palette)


STYLE = stylesheet("dark")
