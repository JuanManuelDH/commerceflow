"""Tema visual Aurora Ledger de CommerceFlow."""

APP_STYLESHEET = r"""
/* ------------------------------------------------------------------
   AURORA LEDGER — una identidad clara, técnica y cálida.
   ------------------------------------------------------------------ */

QWidget {
    color: #17243B;
    font-family: "Segoe UI Variable Text", "Segoe UI";
    font-size: 13px;
}

QMainWindow,
#AppShell,
#ContentStack,
QStackedWidget,
QStackedWidget > QWidget,
QScrollArea,
QAbstractScrollArea,
QAbstractScrollArea::viewport,
QScrollArea > QWidget > QWidget {
    background-color: #F3F5FA;
    border: none;
}

QDialog,
QMessageBox {
    background-color: #F7F8FC;
}

QMenu {
    background: #FFFFFF;
    color: #22344E;
    border: 1px solid #D9E1EC;
    border-radius: 8px;
    padding: 5px;
}

QMenu::item {
    padding: 7px 18px 7px 10px;
    border-radius: 6px;
}

QMenu::item:selected {
    background: #E8F1FA;
    color: #183A65;
}

QToolTip {
    background: #13233F;
    color: #FFFFFF;
    border: 1px solid #334868;
    border-radius: 7px;
    padding: 7px 9px;
}

/* Sidebar ---------------------------------------------------------- */
#Sidebar {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #0B1733,
        stop: 0.52 #10284A,
        stop: 1 #123B56
    );
    border: none;
    border-right: 1px solid #193C5D;
}

#BrandPanel {
    background: rgba(255, 255, 255, 0.075);
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 18px;
}

#BrandLogo {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 #5C72F2,
        stop: 0.52 #3D91D8,
        stop: 1 #27C7B3
    );
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 0.34);
    border-radius: 15px;
    font-size: 17px;
    font-weight: 800;
}

#BrandTitle {
    color: #FFFFFF;
    font-size: 18px;
    font-weight: 750;
}

#BrandSubtitle {
    color: #AFC4DC;
    font-size: 10px;
    font-weight: 550;
}

#NavSection {
    color: #7192B4;
    font-size: 9px;
    font-weight: 800;
    letter-spacing: 1px;
    padding: 9px 10px 3px 10px;
}

QPushButton[nav="true"] {
    background: transparent;
    color: #BED0E2;
    border: 1px solid transparent;
    border-radius: 11px;
    padding: 9px 12px;
    text-align: left;
    font-size: 12px;
    font-weight: 650;
}

QPushButton[nav="true"]:hover {
    background: rgba(255, 255, 255, 0.075);
    color: #FFFFFF;
    border-color: rgba(255, 255, 255, 0.08);
}

QPushButton[nav="true"][active="true"] {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #FFFFFF,
        stop: 1 #EAF6F5
    );
    color: #15335B;
    border: 1px solid #D9EEF0;
    border-left: 4px solid #25B7A8;
    padding-left: 9px;
}

QPushButton[nav="true"][ml="true"] {
    border-left: 3px solid rgba(255, 230, 0, 0.46);
    padding-left: 10px;
}

QPushButton[nav="true"][ml="true"][active="true"] {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #FFE600,
        stop: 1 #FFF3A6
    );
    color: #2D3277;
    border: 1px solid #EAD300;
    border-left: 4px solid #3483FA;
    padding-left: 9px;
}

#SidebarStatus {
    background: rgba(35, 198, 178, 0.14);
    color: #8CE2D5;
    border: 1px solid rgba(52, 217, 197, 0.24);
    border-radius: 9px;
    padding: 7px 10px;
    font-size: 9px;
    font-weight: 750;
}

#SidebarFooter {
    color: #829DB8;
    font-size: 9px;
}

/* Headers ---------------------------------------------------------- */
#TopTitle {
    color: #10203C;
    font-size: 27px;
    font-weight: 760;
}

#TopSubtitle {
    color: #66738A;
    font-size: 13px;
    line-height: 1.35;
}

#Eyebrow {
    color: #2B8F88;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1px;
}

/* Containers ------------------------------------------------------- */
#Panel,
#StatCard {
    background: #FFFFFF;
    border: 1px solid #E1E6F0;
    border-radius: 16px;
}

#Panel:hover {
    border-color: #CFD8E8;
}

#PanelTitle {
    color: #182842;
    font-size: 16px;
    font-weight: 730;
}

#PanelDescription,
#StatLabel,
#HelperText {
    color: #6B778E;
}

#StatCard {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #FFFFFF,
        stop: 1 #FBFCFF
    );
}

#StatAccent[tone="ocean"] { background: #4465E8; }
#StatAccent[tone="mint"] { background: #21B7A5; }
#StatAccent[tone="violet"] { background: #8069D9; }
#StatAccent[tone="amber"] { background: #EAA74B; }
#StatAccent[tone="rose"] { background: #E06780; }
#StatAccent[tone="ml-yellow"] { background: #FFE600; }
#StatAccent[tone="ml-blue"] { background: #3483FA; }
#StatAccent[tone="ml-green"] { background: #00A650; }

#StatLabel {
    font-size: 11px;
    font-weight: 650;
}

#StatValue {
    color: #153D73;
    font-size: 25px;
    font-weight: 780;
}

#StatCard[tone="mint"] #StatValue { color: #137C75; }
#StatCard[tone="violet"] #StatValue { color: #5943A6; }
#StatCard[tone="amber"] #StatValue { color: #9B6420; }
#StatCard[tone="rose"] #StatValue { color: #A74059; }
#StatCard[tone="ml-yellow"] #StatValue { color: #2D3277; }
#StatCard[tone="ml-blue"] #StatValue { color: #2968C8; }
#StatCard[tone="ml-green"] #StatValue { color: #008F45; }

/* Calculadora Mercado Libre --------------------------------------- */
#MLHero {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #FFE600,
        stop: 0.72 #FFE600,
        stop: 1 #FFF3A3
    );
    border: 1px solid #E7D000;
    border-radius: 16px;
}

#MLHeroTitle {
    color: #2D3277;
    font-size: 27px;
    font-weight: 780;
}

#MLHeroSubtitle {
    color: #4D5186;
    font-size: 13px;
}

#MLBrandBadge {
    background: rgba(255, 255, 255, 0.72);
    border: 1px solid rgba(45, 50, 119, 0.16);
    border-radius: 13px;
}

#MLBrandMark {
    background: #FFFFFF;
    border: 1px solid #D8D9EA;
    border-radius: 17px;
    font-size: 18px;
}

#MLBrandText {
    color: #2D3277;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.5px;
}

#MLSelector {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #FFFBE0,
        stop: 1 #F4F8FF
    );
    border: 1px solid #E7DFA5;
    border-left: 4px solid #FFE600;
    border-radius: 14px;
}

#MLInputsPanel {
    background: #FFFFFF;
    border: 1px solid #E1E6F0;
    border-top: 3px solid #3483FA;
    border-radius: 16px;
}

#MLResultsPanel {
    background: #F8FAFE;
    border: 1px solid #DCE5F1;
    border-top: 3px solid #FFE600;
    border-radius: 16px;
}

#MLAdvancedButton {
    background: #F5F8FE;
    color: #2968C8;
    border: 1px solid #C9DAF5;
    border-radius: 9px;
    padding: 8px 12px;
    font-weight: 700;
}

#MLAdvancedButton:hover {
    background: #EAF2FE;
    border-color: #3483FA;
}

#MLAdvancedPanel {
    background: #F8FAFD;
    border: 1px solid #DCE5F1;
    border-radius: 12px;
}

#MLCalculator QComboBox:focus,
#MLCalculator QDoubleSpinBox:focus {
    border: 2px solid #3483FA;
    padding: 8px 9px;
}

/* Buttons ---------------------------------------------------------- */
QPushButton {
    min-height: 20px;
}

QPushButton[primary="true"] {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #3F5FD9,
        stop: 0.56 #3978D4,
        stop: 1 #22AFA2
    );
    color: #FFFFFF;
    border: none;
    border-radius: 11px;
    padding: 11px 18px;
    font-weight: 750;
}

QPushButton[primary="true"]:hover {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #354FC2,
        stop: 0.56 #2E6AC1,
        stop: 1 #1C998F
    );
}

QPushButton[primary="true"]:pressed {
    background: #294D9B;
}

QPushButton[secondary="true"] {
    background: #F3F7FC;
    color: #284E80;
    border: 1px solid #D7E1EE;
    border-radius: 11px;
    padding: 10px 16px;
    font-weight: 700;
}

QPushButton[secondary="true"]:hover {
    background: #E9F1FA;
    border-color: #BDCDDF;
}

QPushButton:disabled {
    background: #EEF1F5;
    color: #A2ACBA;
    border-color: #E0E5EC;
}

/* Notices / status ------------------------------------------------- */
#StrategyNotice {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #EDF3FF,
        stop: 1 #EAF9F6
    );
    border: 1px solid #D7E5F2;
    border-radius: 14px;
}

#StrategySaved {
    color: #118269;
    font-weight: 700;
    padding: 5px 2px;
}

#InsightInfo {
    background: #F2F6FC;
    border: 1px solid #DAE4F0;
    border-left: 4px solid #5880DE;
    border-radius: 11px;
}

#InsightOk {
    background: #EDF9F4;
    border: 1px solid #D0EBDF;
    border-left: 4px solid #24A77E;
    border-radius: 11px;
}

#InsightWarning {
    background: #FFF8EA;
    border: 1px solid #F1DDB2;
    border-left: 4px solid #D99735;
    border-radius: 11px;
}

/* Fields ----------------------------------------------------------- */
QLineEdit,
QComboBox,
QDoubleSpinBox,
QSpinBox,
QDateEdit {
    background: #FFFFFF;
    color: #17243B;
    border: 1px solid #CAD4E2;
    border-radius: 9px;
    padding: 9px 10px;
    selection-background-color: #4667D8;
}

QLineEdit:hover,
QComboBox:hover,
QDoubleSpinBox:hover,
QSpinBox:hover,
QDateEdit:hover {
    border-color: #AEBCCE;
}

QLineEdit:focus,
QComboBox:focus,
QDoubleSpinBox:focus,
QSpinBox:focus,
QDateEdit:focus {
    border: 2px solid #3D8FC5;
    padding: 8px 9px;
}

QComboBox::drop-down,
QDoubleSpinBox::up-button,
QDoubleSpinBox::down-button,
QSpinBox::up-button,
QSpinBox::down-button {
    border: none;
    background: transparent;
    width: 24px;
}

QCheckBox {
    color: #33445C;
    spacing: 8px;
}

QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border: 1px solid #AAB8CA;
    border-radius: 5px;
    background: #FFFFFF;
}

QCheckBox::indicator:checked {
    background: #27A89D;
    border-color: #27A89D;
}

/* Tabs ------------------------------------------------------------- */
QTabWidget::pane {
    background: #FFFFFF;
    border: 1px solid #E1E6F0;
    border-radius: 13px;
    top: -1px;
}

QTabBar::tab {
    background: #E9EDF4;
    color: #68758A;
    border: none;
    padding: 10px 18px;
    margin-right: 4px;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    font-weight: 650;
}

QTabBar::tab:selected {
    background: #FFFFFF;
    color: #204B7A;
    border-top: 3px solid #27AFA3;
    padding-top: 7px;
}

QTabBar::tab:hover:!selected {
    background: #DFE6EF;
}

/* Tables ----------------------------------------------------------- */
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #F7F9FC;
    color: #23334A;
    border: 1px solid #DEE5EF;
    border-radius: 11px;
    gridline-color: #EDF1F6;
    selection-background-color: #DDE9FB;
    selection-color: #152A47;
    outline: none;
}

QTableWidget::item {
    padding: 6px;
    border-bottom: 1px solid #EEF2F6;
}

QTableWidget::item:selected {
    background: #DCE8F8;
    color: #142D4E;
}

QHeaderView::section {
    background: #EAF0F7;
    color: #30445F;
    border: none;
    border-right: 1px solid #DCE4EE;
    border-bottom: 1px solid #D6DFEA;
    padding: 9px;
    font-size: 11px;
    font-weight: 750;
}

QTableCornerButton::section {
    background: #EAF0F7;
    border: none;
}

/* Branding settings ------------------------------------------------ */
#BrandPreview {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 #0E2140,
        stop: 1 #164E65
    );
    color: #FFFFFF;
    border: 1px solid #315871;
    border-radius: 16px;
    font-size: 24px;
    font-weight: 800;
}

#BrandingHint {
    color: #718096;
    font-size: 11px;
}

/* Scrollbars ------------------------------------------------------- */
QScrollBar:vertical {
    background: transparent;
    width: 11px;
    margin: 4px 2px 4px 2px;
}

QScrollBar::handle:vertical {
    background: #BCC8D8;
    border-radius: 5px;
    min-height: 38px;
}

QScrollBar::handle:vertical:hover {
    background: #9EADBF;
}

QScrollBar:horizontal {
    background: transparent;
    height: 11px;
    margin: 2px 4px 2px 4px;
}

QScrollBar::handle:horizontal {
    background: #BCC8D8;
    border-radius: 5px;
    min-width: 38px;
}

QScrollBar::add-line,
QScrollBar::sub-line {
    width: 0;
    height: 0;
}

QSplitter::handle {
    background: #E1E6EE;
}
"""
