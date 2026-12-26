import os
from PySide6.QtCore import Qt, Signal, QPropertyAnimation, QEasingCurve, QRect, QPoint, QSettings, QTimer
from PySide6.QtGui import QColor, QPainter, QLinearGradient, QPen, QPolygon, QPixmap
from loading.vitesse_loading import acquisition_text
from PySide6.QtWidgets import (QGridLayout, QPushButton, QVBoxLayout,
                               QLabel, QSizePolicy, QHBoxLayout, QDialog, QApplication,
                               QFrame, QFileDialog, QMessageBox, QComboBox, QWidget)

from tools.theme import theme, glass_rgba
from tools import window_glass
from core.model import Isotope, element_data
from loading import nu_blanking
from utils.qt_layouts import remove_widgets
from widget.modern_controls import marks_qss
import logging
_itk_log = logging.getLogger("IsotopeTrack.widget.periodic_table_widget")

PRESET_LISTS = {
    '71A': ['Ag', 'Al', 'As', 'B', 'Ba', 'Be', 'Ca', 'Cd', 'Ce', 'Co', 'Cr', 'Cs', 'Cu', 'Dy', 
            'Er', 'Eu', 'Fe', 'Ga', 'Gd', 'Ho', 'K', 'La', 'Lu', 'Mg', 'Mn', 'Na', 'Nd', 'Ni', 
            'P', 'Pb', 'Pr', 'Rb', 'S', 'Se', 'Sm', 'Sr', 'Th', 'Tl', 'Tm', 'U', 'V', 'Yb', 'Zn'],
            
    'EPA200.7': ['Al', 'Sb', 'As', 'Ba', 'Be', 'B', 'Cd', 'Ca', 'Cr', 'Co', 'Cu', 'Fe', 'Pb', 
                 'Li', 'Mg', 'Mn', 'Hg', 'Mo', 'Ni', 'P', 'K', 'Se', 'Si', 'Ag', 'Na', 'Sr', 
                 'Tl', 'Sn', 'Ti', 'V', 'Zn'],
                 
    'QCS-27': ['Al', 'Sb', 'As', 'Ba', 'Be', 'B', 'Cd', 'Ca', 'Cr', 'Co', 'Cu', 'Fe', 'Pb', 
               'Mg', 'Mn', 'Mo', 'Ni', 'K', 'Se', 'Si', 'Ag', 'Na', 'Sr', 'Tl', 'Ti', 'V', 'Zn'],
               
    'SCP-QC4': ['Al', 'Ag', 'Sb', 'As', 'B', 'Ba', 'Be', 'Ca', 'Cd', 'Cr', 'Co', 'Cu', 'Fe', 
                'K', 'Pb', 'Mg', 'Mn', 'Mo', 'Na', 'Ni', 'Se', 'Si', 'Tl', 'Ti', 'V', 'Zn'],
                
    'SCP-QC3': ['Sb', 'As', 'Be', 'Cd', 'Ca', 'Cr', 'Co', 'Cu', 'Fe', 'Pb', 'Li', 'Mg', 'Mn', 
                'Mo', 'Ni', 'Se', 'Sr', 'Tl', 'Ti', 'V', 'Zn'],
                
    'QC-PE21': ['Sb', 'As', 'Be', 'Cd', 'Ca', 'Cr', 'Co', 'Cu', 'Fe', 'Li', 'Pb', 'Mg', 'Mn', 
                'Mo', 'Ni', 'Se', 'Sr', 'Tl', 'Ti', 'V', 'Zn'],
                
    '68A-B': ['Sb', 'Ge', 'Hf', 'Mo', 'Nb', 'Si', 'Ag', 'Ta', 'Te', 'Sn', 'Ti', 'W', 'Zr'],
    
    '68B-C': ['Au', 'Ir', 'Os', 'Pd', 'Pt', 'Rh', 'Ru'],
    
    'CMS-1 Rare Earth': ['Ce', 'Dy', 'Er', 'Eu', 'Gd', 'Ho', 'La', 'Lu', 'Nd', 'Pr', 'Sm', 
                         'Sc', 'Tb', 'Th', 'Tm', 'U', 'Yb', 'Y'],
                         
    'CMS-2 Precious Metals': ['Au', 'Ir', 'Pd', 'Pt', 'Re', 'Rh', 'Ru', 'Te'],
    
    'CWW-TM-H': ['Hg', 'Be', 'Ag', 'Se', 'Al', 'As', 'Ba', 'Cd', 'Mn', 'Mo', 'Sr', 'Sb', 
                 'B', 'Fe', 'Tl', 'Cr', 'Co', 'Cu', 'Pb', 'Ni', 'V', 'Zn'],
                 
    'QC-MTL': ['Ag', 'Al', 'As', 'Ba', 'Be', 'Ca', 'Cd', 'Cr', 'Cu', 'Fe', 'Mn', 'Ni', 
               'Pb', 'Sb', 'Se', 'Tl', 'Zn'],
               
    'EPA 200.8': ['Al', 'Sb', 'As', 'Ba', 'Be', 'Cd', 'Cr', 'Co', 'Cu', 'Pb', 'Mn', 'Hg', 
                  'Mo', 'Ni', 'Se', 'Ag', 'Tl', 'Th', 'U', 'V', 'Zn'],
                  
    'QCS-21': ['Sb', 'As', 'Be', 'Cd', 'Ca', 'Cr', 'Co', 'Cu', 'Fe', 'Pb', 'Li', 'Mg', 
               'Mn', 'Mo', 'Ni', 'Se', 'Sr', 'Tl', 'Ti', 'V', 'Zn'],
               
    'ICPMS-TS-16': ['Ba', 'Be', 'Ce', 'Co', 'In', 'Li', 'Mg', 'Pb', 'Rh', 'Tl', 'U', 'Y'],
    
    'QCS-1': ['As', 'Be', 'Ca', 'Cd', 'Co', 'Cr', 'Cu', 'Fe', 'Mg', 'Mn', 'Mo', 'Ni', 
              'Pb', 'Sb', 'Se', 'Ti', 'Tl', 'V', 'Zn'],
              
    'SRM 1640a': ['Al', 'Sb', 'As', 'Ba', 'Be', 'B', 'Cd', 'Cr', 'Co', 'Cu', 'Fe', 'Pb', 
                  'Mn', 'Mo', 'Ni', 'Se', 'Ag', 'Sr', 'Tl', 'U', 'V', 'Zn'],
                  
    'CRM-TMDW': ['Ag', 'Te', 'Sb', 'Bi', 'Cd', 'Rb', 'Se', 'Tl', 'U', 'Be', 'Cr', 'Cu', 
                 'Li', 'Co', 'V', 'Pb', 'Mn', 'Ba', 'Ni', 'Zn', 'As', 'Fe', 'Mo', 'Al', 
                 'Sr', 'K', 'Na', 'Mg', 'Ca'],
                 
    'CRM-Soil-B': ['Al', 'As', 'Ba', 'Ca', 'Cd', 'Cu', 'Fe', 'K', 'Mg', 'Mn', 'Na', 'Ni', 
                   'P', 'Pb', 'Sb', 'Si', 'Th', 'U', 'V', 'Zn'],
                   
    'ICP-MSCS-PE3': ['Al', 'As', 'Ba', 'Be', 'Bi', 'Cd', 'Ca', 'Cs', 'Cr', 'Co', 'Cu', 
                     'Ga', 'In', 'Fe', 'Pb', 'Li', 'Mg', 'Mn', 'Ni', 'K', 'Rb', 'Se', 
                     'Ag', 'Na', 'Sr', 'Tl', 'U', 'V', 'Zn']
}


_LOADED_LISTS_KEY = "periodic_table/loaded_lists"


def loaded_lists():
    """
    Element lists loaded from files in the periodic table, by name.

    Every list opened with the periodic table's Load button is remembered
    under its file name (``68B-A.txt`` → ``68B-A``), across restarts, so
    the name can be recognised in sample names like a built-in preset.

    Returns:
        {list name: [element symbols]}.
    """
    try:
        import json
        raw = QSettings("IsotopeTrack", "IsotopeTrack").value(_LOADED_LISTS_KEY, "{}")
        data = json.loads(raw) if isinstance(raw, str) else {}
        return {str(k): [str(e) for e in v] for k, v in data.items() if isinstance(v, list)}
    except Exception:
        _itk_log.exception("Could not read the loaded element lists")
        return {}


def remember_loaded_list(name, symbols):
    """Remember the element list *name* (see :func:`loaded_lists`)."""
    try:
        import json
        lists = loaded_lists()
        lists[str(name)] = sorted(set(symbols))
        QSettings("IsotopeTrack", "IsotopeTrack").setValue(_LOADED_LISTS_KEY, json.dumps(lists))
    except Exception:
        _itk_log.exception("Could not remember the loaded element list")


def named_element_lists():
    """Built-in presets and the lists loaded from files, by name."""
    return {**PRESET_LISTS, **loaded_lists()}

class AnimatedButton(QPushButton):
    def __init__(self, parent=None):
        """Initialize the animated button for periodic table elements.

        Args:
            parent: Parent widget for the button
        """
        super().__init__(parent)
        self._scale = 1.0
        self.isotope_display = None
        self.highlight_percentage = 0
        self.selected_abundances = []
        self.blank_mark = None
        self.highlight_color = QColor(153,153,153)
        self.is_selected = False
        self._element_data = None

    def set_element_data(self, element_data):
        """Cache element data to avoid repeated lookups.

        Args:
            element_data: Dictionary containing element information
        """
        self._element_data = element_data

    def set_isotope_display(self, display):
        """Set the isotope display widget for this button.

        Args:
            display: IsotopeDisplay widget instance
        """
        self.isotope_display = display
        display.set_parent_button(self)

    def paintEvent(self, event):
        """Paint the button with highlight gradient overlay.

        Args:
            event: Paint event object
        """
        super().paintEvent(event)
        enabled = self.isEnabled()
        selected = self.highlight_percentage > 0
        mark = self.blank_mark if enabled else None
        if not selected and not mark:
            return
        painter = QPainter(self)
        if not painter.isActive():
            return
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            if selected and not enabled:
                painter.setPen(QPen(QColor(theme.palette.accent), 2))
                painter.setBrush(Qt.NoBrush)
                painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 6, 6)
                return
            if selected:
                highlight_height = int(self.height() * (min(self.highlight_percentage, 100) / 100))
                gradient = QLinearGradient(0, self.height() - highlight_height, 0, self.height())
                gradient.setColorAt(0, self.highlight_color)
                gradient.setColorAt(1, QColor(255, 255, 255, 0))
                painter.fillRect(0, self.height() - highlight_height, self.width(), highlight_height, gradient)
            if mark == "blanked":
                painter.save()
                painter.setClipRect(self.rect().adjusted(2, 2, -2, -2))
                painter.setPen(QPen(QColor(230, 70, 70, 150), 2))
                for x in range(-self.height(), self.width(), 8):
                    painter.drawLine(x, self.height(), x + self.height(), 0)
                painter.restore()
            elif mark == "notched":
                painter.save()
                painter.setClipRect(self.rect().adjusted(2, 2, -2, -2))
                for color, width in ((QColor(30, 30, 40, 170), 5), (QColor(255, 193, 60, 230), 2)):
                    painter.setPen(QPen(color, width))
                    for x in range(-self.height(), self.width(), 10):
                        painter.drawLine(x, 0, x + self.height(), self.height())
                painter.restore()
            elif mark in ("auto", "part_notched"):
                size = 10
                w = self.width()
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#f5a623"))
                painter.drawPolygon(QPolygon([QPoint(w - size - 3, 3), QPoint(w - 3, 3), QPoint(w - 3, size + 3)]))
        finally:
            painter.end()

    def set_highlight(self, percentage, accumulate=True):
        """Set or accumulate highlight percentage for the button.

        Args:
            percentage: Highlight percentage value
            accumulate: Whether to add to existing highlights or replace
        """
        if accumulate:
            self.selected_abundances.append(percentage)
            self.highlight_percentage = min(sum(self.selected_abundances), 100)
        else:
            self.selected_abundances = [percentage]
            self.highlight_percentage = min(percentage, 100)
        self.update()

    def remove_highlight(self, percentage):
        """Remove a specific highlight percentage value.

        Args:
            percentage: Highlight percentage value to remove
        """
        if percentage in self.selected_abundances:
            self.selected_abundances.remove(percentage)
            self.highlight_percentage = min(sum(self.selected_abundances), 100)
        self.update()

    def clear_highlights(self):
        """Clear all highlight values from the button.

        Args:
            None
        """
        self.selected_abundances = []
        self.highlight_percentage = 0
        self.update()

    def mousePressEvent(self, event):
        """Handle mouse press events for isotope selection.

        Args:
            event: Mouse press event object
        """
        if not self._element_data:
            return
            
        if event.button() == Qt.LeftButton:
            self.is_selected = not self.is_selected
            
            if self.is_selected:
                preferred_isotope = IsotopeDisplay.PREFERRED_ISOTOPES.get(self._element_data['symbol'])
                
                if preferred_isotope and self.isotope_display:
                    for isotope in self._element_data['isotopes']:
                        mass = isotope['mass'] if isinstance(isotope, dict) else isotope
                        abundance = isotope.get('abundance', 0) if isinstance(isotope, dict) else 0
                        if Isotope(mass, self._element_data['symbol']).name == preferred_isotope:
                            self.isotope_display.select_preferred_isotope(mass)
                            periodic_table = self.parent()
                            periodic_table.isotope_selected.emit(self._element_data['symbol'], mass, abundance)
                            break
            else:
                self.clear_highlights()
                if self.isotope_display:
                    self.isotope_display.clear_selection()
            
            periodic_table = self.parent()
            periodic_table.close_all_isotope_displays_except(None)
            
        elif event.button() == Qt.RightButton:
            periodic_table = self.parent()
            periodic_table.close_all_isotope_displays_except(self)
            if self.isotope_display:
                pos = self.mapToGlobal(self.rect().topRight())
                pos = periodic_table.mapFromGlobal(pos)
                self.isotope_display.toggle_at_position(pos)
        
        event.accept()

       
class SelectableIsotopeLabel(QLabel):
    
    clicked = Signal(object, float)
    
    def __init__(self, text, isotope_mass, is_preferred=False, parent=None):
        """Initialize selectable isotope label.

        Args:
            text: Label text to display
            isotope_mass: Mass value of the isotope
            is_preferred: Whether this is the preferred isotope
            parent: Parent widget
        """
        super().__init__(text, parent)
        self.isotope_mass = isotope_mass
        self.is_selected = False
        self.is_preferred = is_preferred
        self.setCursor(Qt.PointingHandCursor)
        self.updateStyle()
        font = self.font()
        font.setPointSize(9)
        self.setFont(font)
        
    def setSelected(self, selected):
        """Set the selection state of the label.

        Args:
            selected: Boolean selection state
        """
        self.is_selected = selected
        self.updateStyle()
        
    def updateStyle(self):
        """Update the visual style based on selection and preference state.

        Args:
            None
        """
        base_style = """
            padding: 4px;
            border-radius: 3px;
            margin: 1px;
            color: white;
        """
        
        if self.is_selected:
            self.setStyleSheet(base_style + """
                background: rgba(0, 188, 212, 180);
                border: 1px solid rgba(0, 188, 212, 220);
            """)
        else:
            if self.is_preferred:
                self.setStyleSheet(base_style + """
                    background: rgba(61, 61, 61, 180);
                    border: 1px solid rgba(76, 175, 80, 220);
                """)
            else:
                self.setStyleSheet(base_style + """
                    background: rgba(61, 61, 61, 180);
                    border: 1px solid rgba(61, 61, 61, 220);
                """)
            
    def mousePressEvent(self, event):
        """Handle mouse press events on the label.

        Args:
            event: Mouse press event object
        """
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self, self.isotope_mass)
        super().mousePressEvent(event)
        
    def enterEvent(self, event):
        """Handle mouse enter events for hover effect.

        Args:
            event: Enter event object
        """
        if not self.is_selected:
            hover_style = """
                padding: 4px;
                border-radius: 3px;
                margin: 1px;
                color: white;
                background: rgba(71, 71, 71, 200);
            """
            if self.is_preferred:
                hover_style += "border: 1px solid rgba(76, 175, 80, 240);"
            else:
                hover_style += "border: 1px solid rgba(71, 71, 71, 240);"
            self.setStyleSheet(hover_style)
        super().enterEvent(event)
        
    def leaveEvent(self, event):
        """Handle mouse leave events to restore normal style.

        Args:
            event: Leave event object
        """
        self.updateStyle()
        super().leaveEvent(event)

class IsotopeDisplay(QFrame):
    
    isotope_selected = Signal(str, float, float)
    
    
    PREFERRED_ISOTOPES = {
        'H': '1H', 'He': '4He', 'Li': '7Li', 'Be': '9Be', 'B': '10B', 'C': '12C',
        'N': '14N', 'O': '16O', 'F': '19F', 'Ne': '20Ne', 'Na': '23Na', 'Mg': '24Mg',
        'Al': '27Al', 'Si': '29Si', 'P': '31P', 'S': '33S', 'Cl': '35Cl', 'Ar': '40Ar',
        'K': '39K', 'Ca': '44Ca', 'Sc': '45Sc', 'Ti': '47Ti', 'V': '51V', 'Cr': '52Cr',
        'Mn': '55Mn', 'Fe': '56Fe', 'Co': '59Co', 'Ni': '60Ni', 'Cu': '63Cu', 'Zn': '66Zn',
        'Ga': '71Ga', 'Ge': '72Ge', 'As': '75As', 'Se': '80Se', 'Br': '81Br', 'Kr': '84Kr',
        'Rb': '85Rb', 'Sr': '88Sr', 'Y': '89Y', 'Zr': '90Zr', 'Nb': '93Nb', 'Mo': '95Mo',
        'Tc': '99Tc', 'Ru': '101Ru', 'Rh': '103Rh', 'Pd': '105Pd', 'Ag': '107Ag', 'Cd': '111Cd',
        'In': '115In', 'Sn': '118Sn', 'Sb': '121Sb', 'Te': '128Te', 'I': '127I', 'Xe': '132Xe',
        'Cs': '133Cs', 'Ba': '137Ba', 'La': '139La', 'Ce': '140Ce', 'Pr': '141Pr', 'Nd': '146Nd',
        'Pm': '147Pm', 'Sm': '147Sm', 'Eu': '153Eu', 'Gd': '157Gd', 'Tb': '159Tb', 'Dy': '163Dy',
        'Ho': '165Ho', 'Er': '166Er', 'Tm': '169Tm', 'Yb': '172Yb', 'Lu': '175Lu', 'Hf': '178Hf',
        'Ta': '181Ta', 'W': '182W', 'Re': '185Re', 'Os': '189Os', 'Ir': '193Ir', 'Pt': '195Pt',
        'Au': '197Au', 'Hg': '202Hg', 'Tl': '205Tl', 'Pb': '208Pb', 'Bi': '209Bi', 'Th': '232Th',
        'U': '238U'
    }
    
    def __init__(self, parent=None):
        """Initialize the isotope display panel.

        Args:
            parent: Parent widget
        """
        super().__init__(parent)
        self.setStyleSheet("""
            QFrame {
                background-color: rgba(45, 45, 45, 220);
                border: 1px solid #444;
                border-radius: 3px;
                padding: 6px;
            }
        """)
        
        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(3, 3, 3, 3)
        self.layout.setSpacing(2)
        self.setLayout(self.layout)
        self.selected_isotopes = set()
        self.setMouseTracking(True)
        self.hide()
        self.is_visible = False
        self.element_symbol = None
        self.parent_button = None
        self.element_data = None
        self.available_masses = None
    
    def get_selected_isotopes_data(self):
        """
        Return selected isotopes in a serializable format.
        
        Args:
            None
            
        Returns:
            list: List of tuples containing (symbol, mass) pairs
        """
        return [(symbol, mass) for symbol, mass in self.selected_isotopes]
        
    def load_selected_isotopes(self, isotopes_data):
        """Load selected isotopes from saved data.

        Args:
            isotopes_data: List of tuples containing (symbol, mass) pairs
        """
        self.selected_isotopes = set((symbol, mass) for symbol, mass in isotopes_data)
        for mass, label in self.mass_labels.items():
            label.setSelected((self.element_symbol, mass) in self.selected_isotopes)

        
    def set_available_masses(self, available_masses):
        """Set the available masses from loaded data.

        Args:
            available_masses: List or array of available mass values
        """
        self.available_masses = available_masses
        
    def is_isotope_available(self, isotope_mass, tolerance=0.5):
        """
        Check if an isotope mass is available in the loaded data.
        
        Args:
            isotope_mass: Mass value of the isotope to check
            tolerance: Tolerance value for mass matching
            
        Returns:
            bool: True if isotope is available, False otherwise
        """
        if not self.available_masses:
            return True
        return any(abs(available_mass - isotope_mass) < tolerance 
                  for available_mass in self.available_masses)
        
    def set_isotopes(self, element):
        """Set the isotopes to display for an element.

        Args:
            element: Dictionary containing element data
        """
        self.element_data = element
        self.element_symbol = element['symbol']
        
        remove_widgets(self.layout)
                
        preferred_isotope = self.PREFERRED_ISOTOPES.get(element['symbol'])
        
        sorted_isotopes = []
        self.mass_labels = {}
        
        for isotope in element['isotopes']:
            if isinstance(isotope, dict):
                mass = isotope['mass']
                label = isotope['label']
                abundance = isotope.get('abundance', 0)
            else:
                mass = isotope
                label = Isotope(mass, element['symbol']).name
                abundance = 0
                
            if not self.is_isotope_available(mass):
                continue
                
            is_preferred = preferred_isotope and label == preferred_isotope
            if is_preferred:
                label = f"{label} ✓"
                
            sorted_isotopes.append((mass, label, abundance, is_preferred))
            
        if not sorted_isotopes:
            no_isotopes_label = QLabel("No isotopes available in data range")
            no_isotopes_label.setStyleSheet("""
                QLabel {
                    padding: 8px;
                    color: #888;
                    font-style: italic;
                    text-align: center;
                }
            """)
            self.layout.addWidget(no_isotopes_label)
            self.adjustSize()
            return
            
        sorted_isotopes.sort(key=lambda x: x[0])
        
        for mass, label, abundance, is_preferred in sorted_isotopes:
            display_text = f"{label} ({abundance:.1f}%)" if abundance > 0 else label
            note = getattr(self, "mass_notes", {}).get(mass)
            if note:
                display_text = f"{display_text} — {note}"
            isotope_label = SelectableIsotopeLabel(display_text, mass, is_preferred, self)
            
            self.mass_labels[mass] = isotope_label
            
            if (self.element_symbol, mass) in self.selected_isotopes:
                isotope_label.setSelected(True)
            
            isotope_label.clicked.connect(self.on_isotope_clicked)
            self.layout.addWidget(isotope_label)
            
        self.adjustSize()
        
    
    def set_parent_button(self, button):
        """Set the parent button for this isotope display.

        Args:
            button: AnimatedButton instance
        """
        self.parent_button = button
        
    def toggle_at_position(self, pos):
        """Toggle visibility of the display at a specific position.

        Args:
            pos: QPoint position to display at
        """
        if self.is_visible:
            self.hide_with_animation()
        else:
            self.show_at_position(pos)
            
    def hide_with_animation(self):
        """Hide the display with animation effect.

        Args:
            None
        """
        if not self.isVisible():
            return
            
        self.anim = QPropertyAnimation(self, b"geometry")
        self.anim.setDuration(150)
        start_rect = self.geometry()
        end_rect = QRect(self.x(), self.y(), 0, self.height())
        self.anim.setStartValue(start_rect)
        self.anim.setEndValue(end_rect)
        self.anim.setEasingCurve(QEasingCurve.InQuad)
        self.anim.finished.connect(self._on_hide_finished)
        self.anim.start()
        
    def _on_hide_finished(self):
        """Handle animation finished event for hiding.

        Args:
            None
        """
        self.hide()
        self.is_visible = False
        

    def show_at_position(self, pos):
        """Show the display at a specific position with animation.

        Args:
            pos: QPoint position to display at
        """
        parent = self.parent()
        parent_rect = parent.rect()
        margin = 4

        self.adjustSize()
        ideal_width = max(120, self.sizeHint().width())
        ideal_height = self.sizeHint().height()

        button_tl = parent.mapFromGlobal(self.parent_button.mapToGlobal(QPoint(0, 0)))
        button_rect = QRect(button_tl, self.parent_button.size())

        relative_x = button_rect.x() / max(1, parent_rect.width())
        is_right_side = relative_x > 0.5

        if is_right_side:
            x = button_rect.left() - ideal_width
        else:
            x = button_rect.right()
        x = max(margin, min(x, parent_rect.right() - margin - ideal_width))

        y = button_rect.top()
        if y + ideal_height > parent_rect.bottom() - margin:
            y = parent_rect.bottom() - margin - ideal_height
        y = max(margin, y)

        pos = QPoint(x, y)
        
        self.move(pos)
        self.show()
        self.raise_()
        self.is_visible = True
        
        self.anim = QPropertyAnimation(self, b"geometry")
        self.anim.setDuration(150)
        
        if is_right_side:
            start_rect = QRect(pos.x() + ideal_width, pos.y(), 0, ideal_height)
            end_rect = QRect(pos.x(), pos.y(), ideal_width, ideal_height)
        else:
            start_rect = QRect(pos.x(), pos.y(), 0, ideal_height)
            end_rect = QRect(pos.x(), pos.y(), ideal_width, ideal_height)
            
        self.anim.setStartValue(start_rect)
        self.anim.setEndValue(end_rect)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.start()

    def mousePressEvent(self, event):
        """Handle mouse press events on the display.

        Args:
            event: Mouse press event object
        """
        if not self.rect().contains(event.position().toPoint()):
            self.hide_with_animation()
        super().mousePressEvent(event)
        
    
    def get_selected_isotopes(self):
        """
        Get list of selected isotopes.
        
        Args:
            None
            
        Returns:
            list: List of selected isotope tuples
        """
        return list(self.selected_isotopes)

    def select_preferred_isotope(self, mass):
        """Select the preferred isotope with given mass.

        Args:
            mass: Mass value of the isotope to select
        """
        if mass in self.mass_labels:
            label = self.mass_labels[mass]
            for other_label in self.mass_labels.values():
                other_label.setSelected(False)
                
            element_data = next((e for e in self.parent().get_elements() 
                               if e['symbol'] == self.element_symbol), None)
            if element_data:
                isotope_data = next((iso for iso in element_data['isotopes'] 
                                   if isinstance(iso, dict) and iso['mass'] == mass), None)
                abundance = isotope_data['abundance'] if isotope_data else 0
            
                identifier = (self.element_symbol, mass)
                self.selected_isotopes.clear()
                self.selected_isotopes.add(identifier)
                
                label.setSelected(True)
                
                if self.parent_button:
                    self.parent_button.set_highlight(abundance, accumulate=False)
                
                self.isotope_selected.emit(self.element_symbol, mass, abundance)

    def on_isotope_clicked(self, label, isotope_mass):
        """Handle isotope label click events.

        Args:
            label: SelectableIsotopeLabel that was clicked
            isotope_mass: Mass value of the clicked isotope
        """
        if not self.element_data:
            return
            
        isotope_data = next((iso for iso in self.element_data['isotopes'] 
                           if isinstance(iso, dict) and iso['mass'] == isotope_mass), None)
        abundance = isotope_data['abundance'] if isotope_data else 0
        
        identifier = (self.element_symbol, isotope_mass)
        if identifier in self.selected_isotopes:
            self.selected_isotopes.remove(identifier)
            label.setSelected(False)
            if self.parent_button:
                self.parent_button.remove_highlight(abundance)
        else:
            self.selected_isotopes.add(identifier)
            label.setSelected(True)
            if self.parent_button:
                self.parent_button.set_highlight(abundance, accumulate=True)
        
        self.isotope_selected.emit(self.element_symbol, isotope_mass, abundance)

    def clear_selection(self):
        """Clear all selections and update button state.

        Args:
            None
        """
        self.selected_isotopes.clear()
        for mass, label in self.mass_labels.items():
            label.setSelected(False)
        if self.parent_button:
            self.parent_button.clear_highlights()


class PeriodicTableWidget(QDialog):
    
    selection_confirmed = Signal(dict)
    element_clicked = Signal(dict)
    isotope_selected = Signal(str, float, float)
    
    def __init__(self, parent=None):
        """Initialize the periodic table widget.

        Args:
            parent: Parent widget
        """
        super().__init__(parent)
        self.setWindowTitle("Periodic Table")
        self.setObjectName("periodicTableWindow")
        self._glass_inset = 0
        self._sample_name = None
        self._sample_masses = None
        self._project_available = {}
        self.buttons = {}
        self.current_element = None
        self.selected_preset = None
        self._elements_list = element_data()
        self._elements_by_symbol = {e['symbol']: e for e in self._elements_list}  
        screen = QApplication.primaryScreen().geometry()
        if screen.width() < 1400 or screen.height() < 900:
            self.scale_factor = 0.8
        else:
            self.scale_factor = 1.0
            
        self.initUI()
        self.add_control_panel()
        self._build_legend()
        self.apply_theme()
        self._theme_cleanup = theme.connect_theme(self.apply_theme)
        self.destroyed.connect(lambda *_: self._theme_cleanup())
        if window_glass.attach(self, self._on_glass_active):
            if getattr(self, "_glass_qt_unified", False):
                self._grid.setContentsMargins(5, 5 + window_glass.TITLEBAR_INSET, 5, 5)
            self.apply_theme()
        
        max_width = min(1200, int(screen.width() * 0.95))
        max_height = min(800, int(screen.height() * 0.9))
        self.setMaximumSize(max_width, max_height)

    def showEvent(self, event):
        """Keep the window invisible until the frosted backdrop is attached on first show.

        Args:
            event: Show event object
        """
        if getattr(self, "_glass_prepared", False) and not getattr(self, "_glass_active", False):
            self.setWindowOpacity(0.0)
            QTimer.singleShot(300, self, lambda: self.setWindowOpacity(1.0))
        super().showEvent(event)

    def resizeEvent(self, event):
        """Keep the tint panel behind the grid the same size as the window.

        Args:
            event: Resize event object
        """
        super().resizeEvent(event)
        body = getattr(self, "_body", None)
        if body is not None:
            body.setGeometry(self.rect())
            body.lower()

    def _on_glass_active(self, inset):
        """Frosted backdrop is on: keep the grid below the window buttons and repaint.

        Args:
            inset (int): Height of the merged title-bar strip.
        """
        self._glass_inset = inset
        self._grid.setContentsMargins(5, 5 + inset, 5, 5)
        self.apply_theme()
        self.setWindowOpacity(1.0)

    def apply_theme(self, *_):
        """Re-apply the theme-driven chrome of the periodic table.

        Updates the widget background, the preset combo, the four toolbar
        buttons (Clear/Save/Load/Confirm), and the two big Save/Load
        buttons in the save-dialog section.  Element-category colours are
        left untouched — alkali stays orange, halogen stays blue — because
        those are semantic chemistry colours, not UI chrome.

        Also refreshes every element button so disabled ones pick up the
        new palette's muted dark look (rather than staying in whatever
        state the previous theme left them).
        """
        p = theme.palette
        if getattr(self, "_glass_active", False) or getattr(self, "_glass_prepared", False):
            self.setStyleSheet(
                f"QWidget#periodicTableWindow {{ background-color: transparent; }}"
                f"QWidget#periodicTableBody {{ background-color: {glass_rgba(p, p.bg_primary)}; }}"
                f"QWidget {{ background-color: transparent; }}"
            )
        else:
            self.setStyleSheet(f"background-color: {p.bg_primary};")

        if hasattr(self, "_preset_label"):
            self._preset_label.setStyleSheet(
                f"color: {p.text_primary}; font-size: 12px;"
            )
        if hasattr(self, "_sample_label"):
            self._sample_label.setStyleSheet(
                f"color: {p.text_muted}; font-size: 12px;"
            )
        self._refresh_legend()

        if hasattr(self, "preset_combo"):
            self.preset_combo.setStyleSheet(f"""
                QComboBox {{
                    background-color: {p.bg_tertiary};
                    color: {p.text_primary};
                    border: 1px solid {p.border};
                    padding: 3px;
                    min-width: 150px;
                    border-radius: 3px;
                    font-size: 12px;
                }}
                QComboBox:hover {{
                    border: 1px solid {p.accent};
                }}
                QComboBox::drop-down {{ border: none; }}
                QComboBox QAbstractItemView {{
                    background-color: {p.bg_secondary};
                    color: {p.text_primary};
                    selection-background-color: {p.accent_soft};
                    selection-color: {p.text_primary};
                    border: 1px solid {p.border};
                    outline: 0;
                }}
            """ + marks_qss(p))

        toolbar_style = self._toolbar_btn_style(p)
        for btn in getattr(self, "_toolbar_buttons", []):
            btn.setStyleSheet(toolbar_style)

        if hasattr(self, "_big_save_button"):
            self._big_save_button.setStyleSheet(self._big_btn_style(p, "save"))
        if hasattr(self, "_big_load_button"):
            self._big_load_button.setStyleSheet(self._big_btn_style(p, "load"))

        self._refresh_all_element_buttons()

    def _refresh_all_element_buttons(self):
        """Re-apply the correct style to every element button based on
        whether it's currently enabled (category colour) or disabled
        (themed dark/neutral).  Also refreshes the inner labels so their
        contrast works on the current background.
        """
        for symbol, btn in getattr(self, "buttons", {}).items():
            element = self._elements_by_symbol.get(symbol)
            if element is None:
                continue
            if btn.isEnabled():
                btn.setStyleSheet(self.get_element_style(element))
                self._refresh_element_button_labels(btn, enabled=True)
            else:
                btn.setStyleSheet(self._disabled_element_style())
                self._refresh_element_button_labels(btn, enabled=False)

    def _refresh_element_button_labels(self, btn, enabled):
        """Update the four internal labels (atomic number, symbol, name,
        mass) on an element button so their text colour reads against the
        current background.

        Enabled buttons have a colored gradient, so the labels stay white
        (original design).  Disabled buttons have a dark-or-light neutral
        background from the theme, so labels use muted theme text.
        """
        layout = btn.layout()
        if layout is None:
            return
        p = theme.palette
        if enabled:
            label_styles = [
                "color: rgba(255, 255, 255, 0.8); font-size: 8px; background-color: transparent;",
                "color: #ffffff; font-size: 16px; font-weight: bold; background-color: transparent;",
                "color: rgba(255, 255, 255, 0.8); font-size: 7px; background-color: transparent;",
                "color: rgba(255, 255, 255, 0.7); font-size: 6px; background-color: transparent;",
            ]
        else:
            label_styles = [
                f"color: {p.text_muted}; font-size: 8px; background-color: transparent;",
                f"color: {p.text_muted}; font-size: 16px; font-weight: bold; background-color: transparent;",
                f"color: {p.text_muted}; font-size: 7px; background-color: transparent;",
                f"color: {p.text_muted}; font-size: 6px; background-color: transparent;",
            ]
       
        style_idx = 0
        for i in range(layout.count()):
            if style_idx >= len(label_styles):
                break
            item = layout.itemAt(i)
            w = item.widget() if item else None
            if w is None:
                continue
            w.setStyleSheet(label_styles[style_idx])
            style_idx += 1

    @staticmethod
    def _toolbar_btn_style(p) -> str:
        """Style for the small control-panel buttons (Clear/Save/Load/Confirm)."""
        return f"""
            QPushButton {{
                background-color: {p.bg_tertiary};
                color: {p.text_primary};
                border: 1px solid {p.border};
                padding: 6px 12px;
                border-radius: 3px;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {p.bg_hover};
                border: 1px solid {p.accent};
            }}
            QPushButton:pressed {{
                background-color: {p.accent_pressed};
                color: {p.text_inverse};
            }}
        """

    @staticmethod
    def _big_btn_style(p, kind) -> str:
        """Style for the big Save/Load Selections buttons.

        kind: 'save' → success-green, 'load' → accent-blue.  Text is always
        white so it reads on both light and dark variants (fixes the
        original 'color: black on #4CAF50' contrast bug).
        """
        bg = p.success if kind == "save" else p.accent
        hover = p.accent_hover
        return f"""
            QPushButton {{
                background-color: {bg};
                color: {p.text_inverse};
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {hover};
            }}
        """

    def _disabled_element_style(self) -> str:
        """Style for an element button whose isotopes aren't in the
        currently-loaded mass range.  Uses palette darks so it fits both
        light and dark themes instead of a hardcoded near-black.
        """
        p = theme.palette
        return f"""
            QPushButton {{
                background: {p.bg_tertiary};
                border: 2px solid {p.border};
                color: {p.text_muted};
                border-radius: 6px;
                padding: 2px;
            }}
        """

    def add_control_panel(self):
        """Add control panel with preset lists and save/load buttons.

        Args:
            None
        """
        control_layout = QHBoxLayout()
        
        self._preset_label = QLabel()
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(['Preset list'] + list(PRESET_LISTS.keys()))
        self.preset_combo.currentTextChanged.connect(self.on_preset_selected)
        
        clear_button = QPushButton("Clear All")
        clear_button.clicked.connect(self.clear_all_selections)
        
        save_button = QPushButton("Save")
        save_button.clicked.connect(self.save_selections)
        
        load_button = QPushButton("Load")
        load_button.clicked.connect(self.load_selections)
        
        confirm_button = QPushButton("Confirm")
        confirm_button.clicked.connect(self.confirm_selections)

        self._toolbar_buttons = [clear_button, save_button, load_button, confirm_button]
        
        control_layout.addWidget(self._preset_label)
        control_layout.addWidget(self.preset_combo)
        control_layout.addWidget(clear_button)
        control_layout.addWidget(save_button)
        control_layout.addWidget(load_button)
        control_layout.addWidget(confirm_button)
        control_layout.addStretch()
        self._sample_label = QLabel("")
        control_layout.addWidget(self._sample_label)
        
        self.layout().addLayout(control_layout, 10, 0, 1, -1)
        
    def confirm_selections(self):
        """Gather all selected elements and isotopes, close, then emit the signal.

        The window holding the table (the table itself, or the dialog it sits
        in) closes before the signal is sent, because loading the selected
        isotopes can take a while and the table should not stay on screen
        meanwhile.

        Args:
            None
        """
        selected_data = {}
        
        for symbol, button in self.buttons.items():
            if button.isotope_display and button.isotope_display.selected_isotopes:
                isotopes = []
                for sym, mass in button.isotope_display.selected_isotopes:
                    if sym == symbol:
                        isotopes.append(mass)
                if isotopes:
                    selected_data[symbol] = isotopes
        
        if selected_data:
            self.window().close()
            QApplication.processEvents()
            self.selection_confirmed.emit(selected_data)
        else:
            QMessageBox.warning(self, "No Selection", 
                              "Please select at least one isotope before confirming.")
        
        
    def add_save_load_buttons(self):
        """Add save and load buttons to the dialog.

        Args:
            None
        """
        button_layout = QHBoxLayout()
        
        self._big_save_button = QPushButton("Save Selections")
        self._big_save_button.clicked.connect(self.save_selections)

        self._big_load_button = QPushButton("Load Selections")
        self._big_load_button.clicked.connect(self.load_selections)

        button_layout.addWidget(self._big_save_button)
        button_layout.addWidget(self._big_load_button)
        button_layout.addStretch()
        
        self.layout().addLayout(button_layout, 10, 0, 1, 18)
        
    def save_selections(self):
        """Save selected isotopes to a simple text file.

        Args:
            None
        """
        selected_isotopes = []
        
        for button in self.buttons.values():
            if button.isotope_display:
                selected = button.isotope_display.get_selected_isotopes_data()
                if selected:
                    selected_isotopes.extend(selected)
        
        if not selected_isotopes:
            QMessageBox.information(self, "Save Selections", "No isotopes are currently selected.")
            return
            
        file_name, _ = QFileDialog.getSaveFileName(
            self,
            "Save Isotope Selections",
            "",
            "Text Files (*.txt)"
        )
        
        if file_name:
            try:
                with open(file_name, 'w', encoding='utf-8') as f:
                    f.write("# Isotope Selection File\n")
                    f.write("# Format: Element:Mass\n")
                    f.write("# Lines starting with # are comments\n\n")
                    
                    sorted_selections = sorted(selected_isotopes, key=lambda x: (x[0], x[1]))
                    
                    f.writelines(f"{symbol}:{mass}\n" for symbol, mass in sorted_selections)
                        
                QMessageBox.information(self, "Success", 
                    f"Selections saved successfully!\n\nSaved {len(selected_isotopes)} isotopes to:\n{file_name}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to save selections: {e!s}")
                
    def load_selections(self):
        """Load selected isotopes from a simple text file.

        Args:
            None
        """
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Load Isotope Selections",
            "",
            "Text Files (*.txt)"
        )
        
        if file_name:
            try:
                self.clear_all_selections()
                
                loaded_selections = []
                invalid_lines = []
                
                with open(file_name, 'r', encoding='utf-8') as f:
                    for line_num, line in enumerate(f, 1):
                        line = line.strip()
                        
                        if not line or line.startswith('#'):
                            continue
                            
                        if ':' in line:
                            try:
                                symbol, mass_str = line.split(':', 1)
                                symbol = symbol.strip()
                                mass = float(mass_str.strip())
                                loaded_selections.append((symbol, mass))
                            except ValueError:
                                _itk_log.exception("Handled exception in load_selections")
                                invalid_lines.append(f"Line {line_num}: {line}")
                        else:
                            invalid_lines.append(f"Line {line_num}: {line}")
                
                if invalid_lines:
                    error_msg = "Some lines could not be parsed:\n" + "\n".join(invalid_lines[:5])
                    if len(invalid_lines) > 5:
                        error_msg += f"\n... and {len(invalid_lines) - 5} more"
                    QMessageBox.warning(self, "Parsing Warnings", error_msg)
                
                if not loaded_selections:
                    QMessageBox.warning(self, "No Data", "No valid isotope selections found in file.")
                    return

                selections_by_element = {}
                for symbol, mass in loaded_selections:
                    if symbol not in selections_by_element:
                        selections_by_element[symbol] = []
                    selections_by_element[symbol].append(mass)

                applied_count, missing_elements = self.update_selection(selections_by_element)
                remember_loaded_list(os.path.splitext(os.path.basename(file_name))[0],
                                     selections_by_element.keys())

                success_msg = f"Successfully loaded {applied_count} isotope selections!"
                if missing_elements:
                    success_msg += f"\n\nNote: The following elements were not found or available:\n{', '.join(missing_elements)}"
                    
                QMessageBox.information(self, "Load Complete", success_msg)
                
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to load selections: {e!s}")

    def update_selection(self, selections_by_element: dict[str, list[float]]) -> tuple[int, list[str]]:
        """
        Updates the buttons with a batch selection of elements by masses.

        It updates the selected isotopes on the periodic table.
        Args:
            selections_by_element: dictionary of elements and their associated selected masses.

        Returns:
            (int) Count of updated elements.
            (list[str]) list of elements that weren't loaded.
        """

        applied_count = 0
        missing_elements = []

        for symbol, masses in selections_by_element.items():
            if symbol not in self.buttons:
                missing_elements.append(symbol)
                continue

            button = self.buttons[symbol]
            if not button.isotope_display or not self._project_available.get(symbol, button.isEnabled()):
                missing_elements.append(symbol)
                continue

            for mass in masses:
                identifier = (symbol, mass)
                button.isotope_display.selected_isotopes.add(identifier)
                if mass not in button.isotope_display.mass_labels:
                    missing_elements.append(f"{symbol}:{mass}")
                    continue
                button.isotope_display.mass_labels[mass].setSelected(True)
                applied_count += 1

                element = self.get_element_by_symbol(symbol)
                if element:
                    isotope_data = next((iso for iso in element['isotopes']
                                         if isinstance(iso, dict) and iso['mass'] == mass), None)
                    abundance = isotope_data['abundance'] if isotope_data else 0
                    button.set_highlight(abundance, accumulate=True)

        return applied_count, missing_elements

    def initUI(self):
        """Initialize the user interface and periodic table grid.

        Args:
            None
        """
        self._body = QWidget(self)
        self._body.setObjectName("periodicTableBody")
        self._body.setAttribute(Qt.WA_StyledBackground, True)
        self._body.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._body.setGeometry(self.rect())
        self._body.lower()

        layout = QGridLayout()
        layout.setSpacing(2)
        layout.setContentsMargins(5, 5, 5, 5)
        self.setLayout(layout)
        self._grid = layout

        self.buttons = {}
        self.current_element = None

        for element in self._elements_list:
            btn = self.create_element_button(element)
            
            col = element['col']
            row = element['row']
            
            if col > 1:
                col += 10
                
            if element['category'] in ['lanthanide', 'actinide']:
                if element['category'] == 'lanthanide':
                    row = 8
                else:
                    row = 9
            else:
                if col > 12:
                    col += 1
                    
            layout.addWidget(btn, row, col)
            self.buttons[element['symbol']] = btn

    def create_element_button(self, element):
        """
        Create a button for a periodic table element.
        
        Args:
            element: Dictionary containing element data
            
        Returns:
            AnimatedButton: Configured element button
        """
        btn = AnimatedButton()
        btn.set_element_data(element)
        
        button_size = int(50 * self.scale_factor)
        btn.setFixedSize(button_size, button_size)
        btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        btn.setStyleSheet(self.get_element_style(element))
        btn.setProperty('element_symbol', element['symbol'])
            
        layout = QVBoxLayout()
        layout.setSpacing(0)
        layout.setContentsMargins(2, 2, 2, 2)

        atomic_number = QLabel(str(element['atomic_number']))
        atomic_number.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        atomic_number.setStyleSheet("color: rgba(255, 255, 255, 0.8); font-size: 8px; background-color: transparent;")

        symbol = QLabel(element['symbol'])
        symbol.setAlignment(Qt.AlignCenter)
        symbol.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: bold; background-color: transparent;")
        
        mass = QLabel(f"{element['mass']:.1f}")
        mass.setAlignment(Qt.AlignCenter)
        mass.setStyleSheet("color: rgba(255, 255, 255, 0.7); font-size: 6px; background-color: transparent;")

        layout.addWidget(atomic_number)
        layout.addStretch()
        layout.addWidget(symbol)
        layout.addWidget(mass)

        btn.setLayout(layout)
        
        isotope_display = IsotopeDisplay(self)
        isotope_display.set_isotopes(element)
        if hasattr(self, 'all_masses') and self.all_masses is not None:
            isotope_display.set_available_masses(self.all_masses)
            isotope_display.set_isotopes(element)
            
        isotope_display.isotope_selected.connect(
            lambda symbol, mass, abundance: self.on_isotope_selected(element, mass, abundance)
        )
        btn.set_isotope_display(isotope_display)
        
        btn.clicked.connect(lambda: self.on_element_button_clicked(element))
        
        return btn
        
    def on_preset_selected(self, preset_name):
        """Handle preset list selection events.

        Args:
            preset_name: Name of the selected preset
        """
        if preset_name == 'Preset list':
            return

        if not hasattr(self, 'all_masses') or self.all_masses is None or len(self.all_masses) == 0:
            QMessageBox.warning(self, "No Data Loaded", 
                "Please load data folders first to ensure proper isotope availability.")
            self.preset_combo.setCurrentText('Preset list')
            return

        if not hasattr(self, 'selected_presets'):
            self.selected_presets = set()
        
        elements = PRESET_LISTS[preset_name]
        
        if preset_name in self.selected_presets:
            self.selected_presets.remove(preset_name)
            
            still_needed_elements = set()
            for other_preset in self.selected_presets:
                if other_preset in PRESET_LISTS:
                    still_needed_elements.update(PRESET_LISTS[other_preset])
            
            elements_to_deselect = set(elements) - still_needed_elements
            
            for symbol in elements_to_deselect:
                if symbol in self.buttons:
                    button = self.buttons[symbol]
                    if not self._project_available.get(symbol, button.isEnabled()):
                        continue
                        
                    if button.isotope_display:
                        element = self.get_element_by_symbol(symbol)
                        if element:
                            preferred_isotope = IsotopeDisplay.PREFERRED_ISOTOPES.get(symbol)
                            if preferred_isotope:
                                for isotope in element['isotopes']:
                                    mass = isotope['mass'] if isinstance(isotope, dict) else isotope
                                    
                                    if not any(abs(avail_mass - mass) < 1.0 for avail_mass in self.all_masses):
                                        continue
                                        
                                    abundance = isotope.get('abundance', 0) if isinstance(isotope, dict) else 0
                                    if Isotope(mass, symbol).name == preferred_isotope:
                                        identifier = (symbol, mass)
                                        if identifier in button.isotope_display.selected_isotopes:
                                            button.isotope_display.selected_isotopes.remove(identifier)
                                            if mass in button.isotope_display.mass_labels:
                                                button.isotope_display.mass_labels[mass].setSelected(False)
                                            button.remove_highlight(abundance)
                                        break
            
        else:
            self.selected_presets.add(preset_name)
            
            for symbol in elements:
                if symbol in self.buttons:
                    button = self.buttons[symbol]
                    if not self._project_available.get(symbol, button.isEnabled()):
                        continue
                        
                    if button.isotope_display:
                        element = self.get_element_by_symbol(symbol)
                        if element:
                            preferred_isotope = IsotopeDisplay.PREFERRED_ISOTOPES.get(symbol)
                            if preferred_isotope:
                                for isotope in element['isotopes']:
                                    mass = isotope['mass'] if isinstance(isotope, dict) else isotope
                                    
                                    if not any(abs(avail_mass - mass) < 1.0 for avail_mass in self.all_masses):
                                        continue
                                        
                                    abundance = isotope.get('abundance', 0) if isinstance(isotope, dict) else 0
                                    if Isotope(mass, symbol).name == preferred_isotope:
                                        if (symbol, mass) not in button.isotope_display.selected_isotopes:
                                            button.isotope_display.select_preferred_isotope(mass)
                                            self.isotope_selected.emit(symbol, mass, abundance)
                                        break
            
            _itk_log.debug(f"Selected preset: {preset_name}")
        
        model = self.preset_combo.model()
        for i in range(model.rowCount()):
            item = model.item(i)
            if item and hasattr(item, 'setCheckState'):
                if item.text() in self.selected_presets:
                    item.setCheckState(Qt.Checked)
                elif item.text() != 'Preset list':
                    item.setCheckState(Qt.Unchecked)
                            
        self.preset_combo.setCurrentText('Preset list')
                    
                                        
    def on_element_button_clicked(self, element):
        """Handle element button click events.

        Args:
            element: Dictionary containing element data
        """
        self.element_clicked.emit(element)
        
    def on_isotope_selected(self, element, mass, abundance):
        """Handle isotope selection with abundance.

        Args:
            element: Dictionary containing element data
            mass: Mass value of selected isotope
            abundance: Abundance percentage of the isotope
        """
        self.isotope_selected.emit(element['symbol'], mass, abundance)
        

    def get_element_style(self, element, highlighted=False):
        """
        Get the style for an element button.
        
        Args:
            element: Dictionary containing element data
            highlighted: Whether button should be highlighted
            
        Returns:
            str: CSS stylesheet string for the button
        """
        category_colors = {
            'alkali': ('#FF7043', '#FF5722'),
            'alkaline': ('#BA68C8', '#9C27B0'),
            'transition': ('#5C6BC0', '#424B82'),
            'post-transition': ('#66BB6A', '#4CAF50'),
            'metalloid': ('#FFA726', '#FF9800'),
            'other': ('#757575', '#4A4A4A'),
            'halogen': ('#42A5F5', '#2196F3'),
            'noble': ('#8D6E63', '#795548'),
            'lanthanide': ('#26C6DA', '#00BCD4'),
            'actinide': ('#79055c', '#79055c')
        }
        
        base_color, darker_color = category_colors.get(element['category'], ('#424242', '#333333'))
        
        if highlighted:
            base_color = QColor(base_color).lighter(150).name()
            darker_color = QColor(darker_color).lighter(150).name()
            
        return f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 {base_color}, stop:1 {darker_color});
                border: 2px solid {darker_color};
                border-radius: 6px;
                padding: 2px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 {QColor(base_color).lighter(120).name()},
                    stop:1 {QColor(darker_color).lighter(120).name()});
                border: 2px solid {QColor(darker_color).lighter(140).name()};
            }}
        """

    def update_element_states(self, available_masses, low_count_elements):
        """Update element button states based on available masses.

        Args:
            available_masses: List of available mass values
            low_count_elements: List of elements with low counts
        """
        for symbol, btn in self.buttons.items():
            element = next((e for e in self.get_elements() if e['symbol'] == symbol), None)
            if element:
                is_available = any(abs(mass - element['mass']) < 0.5 for mass in available_masses)
                is_low_count = symbol in low_count_elements

                if not is_available:
                    btn.setStyleSheet(self._disabled_element_style())
                    self._refresh_element_button_labels(btn, enabled=False)
                elif is_low_count:
                    btn.setStyleSheet("""
                        QPushButton {
                            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #776600, stop:1 #665500);
                            border: 2px solid #776600;
                            border-radius: 6px;
                            padding: 2px;
                        }
                        QPushButton:hover {
                            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #887700, stop:1 #776600);
                        }
                    """)
                    self._refresh_element_button_labels(btn, enabled=True)
                else:
                    btn.setStyleSheet(self.get_element_style(element))
                    self._refresh_element_button_labels(btn, enabled=True)
                btn.setEnabled(is_available)
                
    
    def validate_selections_against_new_range(self):
        """Validate and clear selections that are no longer available in the new mass range.

        Args:
            None
        """
        if not hasattr(self, 'all_masses') or not self.all_masses:
            return
        
        cleared_elements = []
        
        for symbol, button in self.buttons.items():
            if not button.isotope_display:
                continue
                
            element = self.get_element_by_symbol(symbol)
            if not element:
                continue
            
            element_isotopes = []
            for isotope in element['isotopes']:
                if isinstance(isotope, dict):
                    element_isotopes.append(isotope['mass'])
                else:
                    element_isotopes.append(isotope)
            
            is_still_available = any(
                any(abs(available_mass - isotope_mass) < 0.5 
                    for available_mass in self.all_masses)
                for isotope_mass in element_isotopes
            )
            
            if not is_still_available and button.isotope_display.selected_isotopes:
                button.isotope_display.clear_selection()
                button.clear_highlights()
                cleared_elements.append(symbol)
        
        if cleared_elements:
            QMessageBox.information(
                self, 
                "Selections Updated", 
                f"The following elements were deselected because they're not available in the new data:\n\n"
                f"{', '.join(cleared_elements)}\n\n"
                f"Please reselect elements from the updated periodic table."
            )

    def set_sample_context(self, sample_name, sample_masses, blanking=None, acquisition=None):
        """Restrict the table to the masses of the sample that is open.

        Elements found in the project but not in this sample are greyed out
        and cannot be clicked; their selections are kept for the samples
        that have them. Passing ``None`` masses shows the whole project.

        Args:
            sample_name (str | None): Name of the open sample.
            sample_masses (array-like | None): Masses measured in that sample.
            blanking (dict | None): Output of
                :func:`loading.nu_blanking.read_nu_blanking` for that sample,
                or of :func:`loading.tofwerk_tuning.notch_blanking` for a
                TOFWERK one.
            acquisition (dict | None): Output of
                :func:`loading.vitesse_loading.acquisition_summary` for that
                sample: dwell time, accumulations, cycles and run length.
        """
        self._sample_name = sample_name
        self._sample_acquisition = acquisition
        self._sample_masses = None
        self._sample_blanking = blanking
        self._sample_flags = {}
        if sample_masses is not None and len(sample_masses):
            self._sample_masses = [float(m) for m in sample_masses]
            self._sample_flags = nu_blanking.mass_flags(self._sample_masses, blanking)
        self._update_sample_label()
        self._refresh_legend()
        if getattr(self, "all_masses", None) is not None and len(self.all_masses):
            self.update_available_masses(self.all_masses)

    def _blanking_marks(self, symbol):
        """Blanking mark, isotope notes and tooltip text for one element.

        Args:
            symbol (str): Element symbol.

        Returns:
            tuple: (mark, notes, text) where mark is ``'blanked'`` when every
            isotope measured in the sample lies in a window blanked by the
            method, ``'auto'`` when one was autoblanked for part of the run,
            ``'notched'`` or ``'part_notched'`` when the notch filter of a
            TOFWERK instrument attenuates all or some of them, otherwise None;
            notes maps isotope masses to a short label for the isotope list.
        """
        flags = getattr(self, "_sample_flags", {}) or {}
        if not flags:
            return None, {}, ""
        element = self._elements_by_symbol[symbol]
        notes, states = {}, []
        for iso in element['isotopes']:
            mass = iso['mass'] if isinstance(iso, dict) else iso
            f = nu_blanking.isotope_flag(mass, flags)
            if f is None:
                continue
            states.append(f)
            if f['blanked']:
                notes[mass] = "blanked"
            elif f['autoblank_fraction'] > 0:
                notes[mass] = f"autoblanked {100 * f['autoblank_fraction']:.1f} %"
            elif f['notched']:
                notes[mass] = "notch filter"
        if not states:
            return None, notes, ""
        blanking = getattr(self, "_sample_blanking", None) or {}
        if any(f['notched'] for f in states):
            lost = ", ".join(Isotope(m, symbol).name for m, n in notes.items() if n == "notch filter")
            where = ", ".join(f"{n:g}" for n in blanking['notches'])
            mark = "notched" if all(f['notched'] for f in states) else "part_notched"
            return mark, notes, (f"Attenuated by the notch filter in {self._sample_name}: {lost}"
                                 f"\nNotches at m/z {where}")
        if all(f['blanked'] for f in states):
            win = nu_blanking.windows_text(blanking.get('fixed', []))
            return "blanked", notes, f"Blanked by the method in {self._sample_name}" + (f" ({win})" if win else "")
        frac = max(f['autoblank_fraction'] for f in states)
        if frac > 0:
            return "auto", notes, (f"Autoblanked for {100 * frac:.1f} % of the run in {self._sample_name}; "
                                   f"those points are excluded")
        if notes:
            return None, notes, "Some isotopes blanked by the method: " + ", ".join(
                Isotope(m, symbol).name for m, n in notes.items() if n == "blanked")
        return None, notes, ""

    _LEGEND_ITEMS = (
        ("blanked", "Blanked by the method (still selectable)"),
        ("auto", "Autoblanked for part of the run"),
        ("notched", "Attenuated by the notch filter (still selectable)"),
        ("part_notched", "Some isotopes attenuated by the notch filter"),
        ("off", "Not measured in this sample"),
        ("elsewhere", "Selected for other samples"),
    )

    def _build_legend(self):
        """Legend of the element marks, in the empty space above the transition metals."""
        self._legend = QWidget(self)
        self._legend.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay = QVBoxLayout(self._legend)
        lay.setContentsMargins(8, 4, 0, 0)
        lay.setSpacing(3)
        self._legend_rows = []
        for kind, text in self._LEGEND_ITEMS:
            row = QHBoxLayout()
            row.setSpacing(6)
            icon = QLabel()
            label = QLabel(text)
            row.addWidget(icon)
            row.addWidget(label)
            row.addStretch()
            lay.addLayout(row)
            self._legend_rows.append((kind, icon, label))
        lay.addStretch()
        self.layout().addWidget(self._legend, 0, 12, 2, 11)
        self._legend.setVisible(False)
        self._refresh_legend()

    def _legend_swatch(self, kind):
        """Small picture of one element mark, drawn like the buttons.

        Args:
            kind (str): ``'blanked'``, ``'auto'``, ``'notched'``,
                ``'part_notched'``, ``'off'`` or ``'elsewhere'``.

        Returns:
            QPixmap: The swatch.
        """
        p = theme.palette
        dpr = self.devicePixelRatioF() or 1.0
        size = 18
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRect(1, 1, size - 2, size - 2)
        if kind in ("off", "elsewhere"):
            painter.setPen(QPen(QColor(p.border), 1))
            painter.setBrush(QColor(p.bg_tertiary))
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#5b6bd6"))
        painter.drawRoundedRect(rect, 4, 4)
        if kind == "blanked":
            painter.setClipRect(rect)
            painter.setPen(QPen(QColor(230, 70, 70, 190), 1.5))
            for x in range(-size, size, 5):
                painter.drawLine(x, size, x + size, 0)
            painter.setClipping(False)
        elif kind == "notched":
            painter.setClipRect(rect)
            for color, width in ((QColor(30, 30, 40, 170), 3.5), (QColor(255, 193, 60, 230), 1.5)):
                painter.setPen(QPen(color, width))
                for x in range(-size, size, 7):
                    painter.drawLine(x, 0, x + size, size)
            painter.setClipping(False)
        elif kind in ("auto", "part_notched"):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#f5a623"))
            painter.drawPolygon(QPolygon([QPoint(size - 9, 1), QPoint(size - 1, 1), QPoint(size - 1, 9)]))
        elif kind == "elsewhere":
            painter.setPen(QPen(QColor(p.accent), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect, 4, 4)
        painter.end()
        return pm

    def _refresh_legend(self):
        """Redraw the legend for the current theme and show it while a sample is open.

        A TOFWERK sample shows the notch filter marks, other samples the
        blanking ones.
        """
        legend = getattr(self, "_legend", None)
        if legend is None:
            return
        p = theme.palette
        notched = bool((getattr(self, "_sample_blanking", None) or {}).get("notches"))
        hidden = ("blanked", "auto") if notched else ("notched", "part_notched")
        for kind, icon, label in self._legend_rows:
            icon.setVisible(kind not in hidden)
            label.setVisible(kind not in hidden)
            icon.setPixmap(self._legend_swatch(kind))
            label.setStyleSheet(f"color: {p.text_muted}; font-size: 11px; background: transparent;")
        legend.setVisible(bool(getattr(self, "_sample_masses", None)))

    def _update_sample_label(self):
        """Show the followed sample, its mass range, dwell time, accumulations and cycles."""
        lbl = getattr(self, "_sample_label", None)
        if lbl is None:
            return
        parts = []
        if self._sample_masses:
            parts.append(f"{self._sample_name} · m/z {min(self._sample_masses):.1f}–"
                         f"{max(self._sample_masses):.1f}")
        elif getattr(self, "_sample_name", None):
            parts.append(str(self._sample_name))
        acq_line, acq_tip = acquisition_text(getattr(self, "_sample_acquisition", None))
        if acq_line:
            parts.append(acq_line)
        lbl.setText(" · ".join(parts) if self._sample_masses or acq_line else "")
        lbl.setToolTip(acq_tip)

    def update_available_masses(self, available_masses):
        """Update which elements are available based on detected masses.

        An element is clickable when the project has one of its isotopes
        and, if a sample context is set, that sample has one too.

        Args:
            available_masses: List or array of available mass values
        """
        self.all_masses = available_masses
        sample_masses = self._sample_masses
        
        previously_enabled = {symbol: self._project_available.get(symbol, btn.isEnabled())
                              for symbol, btn in self.buttons.items()}
        
        element_availability = {}
        
        for symbol, element in self._elements_by_symbol.items():
            element_isotopes = []
            for isotope in element['isotopes']:
                if isinstance(isotope, dict):
                    element_isotopes.append(isotope['mass'])
                else:
                    element_isotopes.append(isotope)
                    
            isotope_matches = [mass for mass in available_masses 
                            if any(abs(mass - isotope) < 0.5 for isotope in element_isotopes)]
            
            in_sample = True
            if sample_masses is not None:
                isotope_matches = [mass for mass in sample_masses
                                   if any(abs(mass - isotope) < 0.5 for isotope in element_isotopes)]
                in_sample = len(isotope_matches) > 0
            element_availability[symbol] = {
                'is_available': any(abs(mass - isotope) < 0.5
                                    for mass in available_masses for isotope in element_isotopes),
                'in_sample': in_sample,
                'matches': isotope_matches
            }
        
        elements_lost_availability = []
        
        for symbol, btn in self.buttons.items():
            availability_data = element_availability[symbol]
            is_available = availability_data['is_available']
            in_sample = availability_data['in_sample']
            isotope_matches = availability_data['matches']
            self._project_available[symbol] = is_available
            
            mark, notes, extra = self._blanking_marks(symbol) if (is_available and in_sample) else (None, {}, "")
            btn.blank_mark = mark
            if btn.isotope_display:
                btn.isotope_display.mass_notes = notes
                btn.isotope_display.set_available_masses(available_masses)
                element = self._elements_by_symbol[symbol]
                btn.isotope_display.set_isotopes(element)
                
            if previously_enabled.get(symbol, False) and not is_available:
                elements_lost_availability.append(symbol)
                if btn.isotope_display:
                    btn.isotope_display.clear_selection()
                    btn.clear_highlights()
            
            usable = is_available and in_sample
            btn.setEnabled(usable)
            
            if not usable:
                btn.setStyleSheet(self._disabled_element_style())
                self._refresh_element_button_labels(btn, enabled=False)
            else:
                element = self._elements_by_symbol[symbol]
                btn.setStyleSheet(self.get_element_style(element))
                self._refresh_element_button_labels(btn, enabled=True)
            
            element = self._elements_by_symbol[symbol]
            if not is_available:
                tooltip = f"{element['name']} (No matching isotopes)"
            elif not in_sample:
                tooltip = (f"{element['name']}\nNot measured in {self._sample_name} "
                           f"(m/z {min(sample_masses):.1f}–{max(sample_masses):.1f})")
            else:
                tooltip = (f"{element['name']}\n"
                           f"Available isotopes: {', '.join(f'{m:.1f}' for m in isotope_matches)}")
                if extra:
                    tooltip += "\n" + extra
            btn.setToolTip(tooltip)
            btn.update()
                        
    def get_element_by_symbol(self, symbol):
        """
        Get element data by symbol using O(1) lookup.
        
        Args:
            symbol: Element symbol string
            
        Returns:
            dict: Element data dictionary or None if not found
        """
        return self._elements_by_symbol.get(symbol)
    
    
    def close_all_isotope_displays_except(self, current_button):
        """Close all isotope displays except for the specified button.

        Args:
            current_button: Button whose display should remain open (or None to close all)
        """
        for button in self.buttons.values():
            if button != current_button and button.isotope_display:
                if button.isotope_display.isVisible():
                    button.isotope_display.hide_with_animation()
                    
    
    def clear_all_highlights(self):
        """Clear all element highlights.

        Args:
            None
        """
        for element_symbol, button in self.buttons.items():
            element = self.get_element_by_symbol(element_symbol)
            if element:
                button.setStyleSheet(self.get_element_style(element))
    
    def clear_all_selections(self):
        """Clear all selected isotopes and highlights, respecting available mass range.

        Args:
            None
        """
        self.preset_combo.setCurrentText('Preset list')
        
        for button in self.buttons.values():
            if button.isotope_display:
                button.isotope_display.clear_selection()
                button.clear_highlights()
            
        if hasattr(self, 'all_masses') and self.all_masses is not None:
            self.update_available_masses(self.all_masses)
        else:
            for symbol, button in self.buttons.items():
                element = self.get_element_by_symbol(symbol)
                if element:
                    button.setStyleSheet(self.get_element_style(element))

    def clear_selections_in_range_only(self):
        """Clear only selections for elements within the available mass range.

        Args:
            None
        """
        if not hasattr(self, 'all_masses') or self.all_masses is None:
            self.clear_all_selections()
            return
        
        self.preset_combo.setCurrentText('Preset list')
        
        for symbol, button in self.buttons.items():
            element = self.get_element_by_symbol(symbol)
            if not element:
                continue
                
            element_isotopes = []
            for isotope in element['isotopes']:
                if isinstance(isotope, dict):
                    element_isotopes.append(isotope['mass'])
                else:
                    element_isotopes.append(isotope)
            
            has_available_isotopes = any(
                any(abs(available_mass - isotope_mass) < 0.5 
                    for available_mass in self.all_masses)
                for isotope_mass in element_isotopes
            )
            
            if has_available_isotopes and button.isotope_display:
                button.isotope_display.clear_selection()
                button.clear_highlights()
                button.setStyleSheet(self.get_element_style(element))
        
    def get_elements(self):
        """
        Return cached elements list using O(1) operation.
        
        Args:
            None
            
        Returns:
            list: List of element data dictionaries
        """
        return self._elements_list
                    
    
if __name__ == '__main__':
    app = QApplication([])
    
    app.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    window = PeriodicTableWidget()
    window.show()
    app.exec()