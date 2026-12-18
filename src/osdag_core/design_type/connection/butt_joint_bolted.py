"""
Module: butt_joint_bolted.py
Author: Tarandeep, Roushan Raj
Date: 2025-02-26

Description:
    ButtJointBolted is a moment connection module that represents a bolted butt joint connection.
    It inherits from MomentConnection and follows the same structure and design logic as other
    connection modules (e.g., BeamCoverPlate, ColumnCoverPlate) used in Osdag.

Reference:
    - Osdag software guidelines and connection module structure documentation
"""

from .moment_connection import MomentConnection
from ...utils.common.component import *
from ...utils.common.is800_2007 import *
from ...Common import *
from ...design_report.reportGenerator_latex import CreateLatex
from ...Report_functions import *
from ...utils.common.load import Load
from ...custom_logger import CustomLogger
import logging

import math
import os
from importlib.resources import files
from pylatex.utils import NoEscape
from pylatex import Math


class ButtJointBolted(MomentConnection):
    def __init__(self):
        super(ButtJointBolted, self).__init__()
        self.design_status = False
        self.design_for = 'Tension'
        self.axial_force_kN = 0.0
        self.axial_force = 0.0
        self.base_metal_capacity_kN = None
        self.utilization_breakdown = {}
        self.design_error = ''
        self.spacing = None
        self.packing_plate_thickness = 0.0
        self.beta_pkg = 1.0
        self.calculated_cover_plate_thickness = 0.0
        # Create placeholder files on initialization
        self.create_placeholder_files()
        self.hover_dict = {}

    ###############################################
    # Design Preference Functions Start
    ###############################################
    def tab_list(self):
        tabs = []
        # Bolt, Detailing, and Design tabs
        tabs.append(("Bolt", TYPE_TAB_2, self.bolt_values))
        tabs.append(("Detailing", TYPE_TAB_2, self.detailing_values))
        #tabs.append(("Design", TYPE_TAB_2, self.design_values))
        return tabs

    def tab_value_changed(self):
        # No tab value dependencies needed for bolt and detailing
        return []

    def edit_tabs(self):
        return []  # Keep original empty implementation

    def refresh_input_dock(self):
        # Butt joint has no section-designation fields; skip Connection's default refresh
        return []

    def input_dictionary_design_pref(self):
        design_input = []

        # Bolt preferences
        design_input.append(("Bolt", TYPE_COMBOBOX, [
            KEY_DP_BOLT_TYPE,  # For pretensioned/non-pretensioned
            KEY_DP_BOLT_HOLE_TYPE,  # For standard/oversized
            KEY_DP_BOLT_SLIP_FACTOR  # For slip factor as per Table 20
        ]))

        # Detailing preferences
        design_input.append(("Detailing", TYPE_COMBOBOX, [
            KEY_DP_DETAILING_EDGE_TYPE,       # For edge preparation method
            KEY_DP_DETAILING_PACKING_PLATE    # Yes/No; applies β_pkg per IS 800:2007 Cl. 10.3.3.3
        ]))

        return design_input

    def input_dictionary_without_design_pref(self):
        design_input = []

        # Default values for bolt and detailing
        design_input.append((None, [
            KEY_DP_BOLT_TYPE,
            KEY_DP_BOLT_HOLE_TYPE,
            KEY_DP_BOLT_SLIP_FACTOR,
            KEY_DP_DETAILING_EDGE_TYPE,KEY_DP_DETAILING_PACKING_PLATE
        ], ''))

        return design_input

    def get_values_for_design_pref(self, key, design_dictionary):
        # Default values as per requirements
        defaults = {
            KEY_DP_BOLT_TYPE: "Non Pre-tensioned",
            KEY_DP_BOLT_HOLE_TYPE: "Standard",
            KEY_DP_BOLT_SLIP_FACTOR: "0.3",
            KEY_DP_DETAILING_EDGE_TYPE: "Sheared or hand flame cut",
            KEY_DP_DETAILING_PACKING_PLATE: "Yes"
        }
        return defaults.get(key)

    def detailing_values(self, input_dictionary):
        values = {
            KEY_DP_DETAILING_EDGE_TYPE: 'Sheared or hand flame cut',
            KEY_DP_DETAILING_PACKING_PLATE: 'Yes',
        }

        for key in values.keys():
            if key in input_dictionary.keys():
                values[key] = input_dictionary[key]

        detailing = []

        # Edge preparation method; affects min edge/end distances per IS 800:2007 Cl. 10.2.4.2
        t1 = (KEY_DP_DETAILING_EDGE_TYPE, KEY_DISP_DP_DETAILING_EDGE_TYPE, TYPE_COMBOBOX,
            ['Sheared or hand flame cut', 'Rolled, machine-flame cut, sawn and planed'],
            values[KEY_DP_DETAILING_EDGE_TYPE])
        detailing.append(t1)

        # Packing plate required when plates of different thickness are joined (IS 800:2007 Cl. 10.3.3.3)
        t3 = (KEY_DP_DETAILING_PACKING_PLATE, KEY_DISP_DP_DETAILING_PACKING_PLATE, TYPE_COMBOBOX,
              ['Yes', 'No'], values[KEY_DP_DETAILING_PACKING_PLATE])
        detailing.append(t3)

        t4 = ("textBrowser", "", TYPE_TEXT_BROWSER, DETAILING_DESCRIPTION_LAPJOINT, None)
        detailing.append(t4)

        return detailing

    # def bolt_values(self, input_dictionary):
    #     values = {
    #         KEY_DP_BOLT_TYPE: 'Non Pre-tensioned',
    #         KEY_DP_BOLT_HOLE_TYPE: 'Standard',
    #         KEY_DP_BOLT_SLIP_FACTOR: '0.3'
    #     }

    #     for key in values.keys():
    #         if key in input_dictionary.keys():
    #             values[key] = input_dictionary[key]

    #     bolt = []

    #     # Bolt type selection
    #     t1 = (KEY_DP_BOLT_TYPE, "Type", TYPE_COMBOBOX,
    #         ['Non Pre-tensioned', 'Pre-tensioned'],
    #         values[KEY_DP_BOLT_TYPE])
    #     bolt.append(t1)

    #     # Bolt hole type
    #     t2 = (KEY_DP_BOLT_HOLE_TYPE, "Bolt Hole", TYPE_COMBOBOX,
    #         ['Standard', 'Over-sized'],
    #         values[KEY_DP_BOLT_HOLE_TYPE])
    #     bolt.append(t2)

    #     # Slip factor as per Table 20 of IS 800
    #     t3 = (KEY_DP_BOLT_SLIP_FACTOR, "Slip Factor", TYPE_COMBOBOX,
    #         ['0.3', '0.45', '0.5'],
    #         values[KEY_DP_BOLT_SLIP_FACTOR])
    #     bolt.append(t3)

    #     return bolt


    ####################################
    # Design Preference Functions End
    ####################################
    def design_values(self, input_dictionary):
        return []
    def set_osdaglogger(self, key, id):
        """
        Function to set Logger for FinPlate Module
        """
        # @author Arsil Zunzunia

        # Set Custom logger
        logging.setLoggerClass(CustomLogger)

        # Create unique logger name per instance
        unique_logger_name = 'Osdag_butt_joint_bolted_simple_conn'
        self.logger = logging.getLogger(f"{unique_logger_name}_{id}")

        if not isinstance(self.logger, CustomLogger):
            logging.getLogger(unique_logger_name).manager.loggerDict.pop(unique_logger_name, None)
            self.logger = logging.getLogger(f"{unique_logger_name}_{id}")
        
        # Clear any existing handlers
        self.logger.handlers.clear()
        self.logger.setLevel(logging.DEBUG)
        
        # Shared formatter for all handlers
        formatter = logging.Formatter(
            fmt='%(asctime)s - Osdag - %(levelname)s - %(message)s', 
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # ---------- CONSOLE HANDLER ----------
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

        # ---------- FILE HANDLER (CLEAR & RESTART LOG) ----------
        from osdag_core.utils.user_paths import MODULE_LOGS_DIR
        log_dir = MODULE_LOGS_DIR
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file_path = log_dir / f"{unique_logger_name}.log"
        
        file_handler = logging.FileHandler(
            log_file_path,
            mode="w",          # clears previous log
            encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)

        # ---------- GUI HANDLER ----------
        if key is not None:
            gui_handler = OurLog(key)
            gui_handler.setFormatter(formatter)
            self.logger.addHandler(gui_handler)


    def input_value_changed(self):

        lst = []

        t8 = ([KEY_MATERIAL], KEY_MATERIAL, TYPE_CUSTOM_MATERIAL, self.new_material)
        lst.append(t8)

        return lst


    def input_values(self):

        options_list = []

        t16 = (KEY_MODULE, KEY_DISP_BUTTJOINTBOLTED, TYPE_MODULE, None, True, 'No Validator')
        options_list.append(t16)

        t1 = (None, DISP_TITLE_CM, TYPE_TITLE, None, True, 'No Validator')
        options_list.append(t1)

        t5 = (KEY_MATERIAL, KEY_DISP_MATERIAL, TYPE_COMBOBOX, VALUES_MATERIAL, True, 'No Validator')
        options_list.append(t5)

        t31 = (KEY_PLATE1_THICKNESS, KEY_DISP_PLATE1_THICKNESS, TYPE_COMBOBOX, VALUES_PLATETHK_CUSTOMIZED, True, 'Int Validator')
        options_list.append(t31)

        t34 = (KEY_PLATE2_THICKNESS, KEY_DISP_PLATE2_THICKNESS, TYPE_COMBOBOX, VALUES_PLATETHK_CUSTOMIZED, True, 'Int Validator')
        options_list.append(t34)

        t35 = (KEY_PLATE_WIDTH, KEY_DISP_PLATE_WIDTH, TYPE_TEXTBOX, None, True, 'Float Validator')
        options_list.append(t35)

        t36 = (KEY_COVER_PLATE, KEY_DISP_COVER_PLATE, TYPE_COMBOBOX, VALUES_COVER_PLATE, True, 'No Validator')
        options_list.append(t36)

        t6 = (None, DISP_TITLE_FSL, TYPE_TITLE, None, True, 'No Validator')
        options_list.append(t6)

        t17 = (KEY_AXIAL_FORCE, KEY_DISP_AXIAL_FORCE, TYPE_TEXTBOX, None, True, 'Float Validator')
        options_list.append(t17)

        t9 = (None, DISP_TITLE_BOLT, TYPE_TITLE, None, True, 'No Validator')
        options_list.append(t9)

        t10 = (KEY_D, KEY_DISP_D, TYPE_COMBOBOX_CUSTOMIZED, VALUES_D, True, 'No Validator')
        options_list.append(t10)

        t12 = (KEY_GRD, KEY_DISP_GRD, TYPE_COMBOBOX_CUSTOMIZED, VALUES_GRD, True, 'No Validator')
        options_list.append(t12)

        t11 = (KEY_TYP, KEY_DISP_TYP, TYPE_COMBOBOX, VALUES_TYP, True, 'No Validator')
        options_list.append(t11)

        return options_list

    def customized_input(self):

        list1 = []
        t1 = (KEY_GRD, self.grdval_customized)
        list1.append(t1)
        t3 = (KEY_D, self.diam_bolt_customized)
        list1.append(t3)
        t5 = (KEY_PLATE1_THICKNESS, self.plate_thick_customized)
        list1.append(t5)
        t6 = (KEY_PLATE2_THICKNESS, self.plate_thick_customized)
        list1.append(t6)
        return list1

    def spacing(self, status):
        spacing = []

        t00 = (None, "", TYPE_NOTE, "Representative Image for Spacing Details - 3 x 3 pattern considered")
        spacing.append(t00)

        # Use a default image path that exists in the project
        t99 = (None, 'Spacing Details', TYPE_SECTION,
            [str(files("osdag_core.data.ResourceFiles.images").joinpath("ButtJointBolted.png")), 400, 277, ""])  # [image, width, height, caption]
        spacing.append(t99)

        t9 = (KEY_OUT_PITCH, KEY_OUT_DISP_PITCH, TYPE_TEXTBOX, self.plate.pitch_provided if status else '')
        spacing.append(t9)

        t10 = (KEY_OUT_END_DIST, KEY_OUT_DISP_END_DIST, TYPE_TEXTBOX, self.plate.end_dist_provided if status else '')
        spacing.append(t10)

        t11 = (KEY_OUT_GAUGE, KEY_OUT_DISP_GAUGE, TYPE_TEXTBOX, self.plate.gauge_provided if status else '')
        spacing.append(t11)

        t12 = (KEY_OUT_EDGE_DIST, KEY_OUT_DISP_EDGE_DIST, TYPE_TEXTBOX, self.plate.edge_dist_provided if status else '')
        spacing.append(t12)

        return spacing

    def output_values(self, flag):
        out_list = []
        t4 = (None, DISP_TITLE_BOLTD, TYPE_TITLE, None, True)
        out_list.append(t4)

        t2 = (KEY_OUT_D_PROVIDED, KEY_OUT_DISP_D_PROVIDED, TYPE_TEXTBOX,
              self.bolt.bolt_diameter_provided if flag else '', True)
        out_list.append(t2)

        t3 = (KEY_OUT_GRD_PROVIDED, KEY_OUT_DISP_GRD_PROVIDED, TYPE_TEXTBOX,
              self.bolt.bolt_grade_provided if flag else '', True)
        out_list.append(t3)

        t31 = (KEY_OUT_TYP_PROVIDED, KEY_OUT_DISP_TYP_PROVIDED, TYPE_TEXTBOX,
               self.bolt.bolt_type if flag else '', True)
        out_list.append(t31)

        t8 = (KEY_OUT_BOLT_SHEAR, KEY_OUT_DISP_BOLT_SHEAR, TYPE_TEXTBOX,
               self.bolt.bolt_shear_capacity if flag else '', True)
        out_list.append(t8)

        t4 = (KEY_OUT_BOLT_BEARING, KEY_OUT_DISP_BOLT_BEARING, TYPE_TEXTBOX,
               self.bolt.bolt_bearing_capacity if flag else '', True)
        out_list.append(t4)

        t5 = (KEY_OUT_BOLT_CAPACITY, KEY_OUT_DISP_BOLT_CAPACITY, TYPE_TEXTBOX,
               self.bolt.bolt_capacity if flag else '', True)
        out_list.append(t5)

        t17 = (None, DISP_TITLE_BOLTDS, TYPE_TITLE, None, True)
        out_list.append(t17)
        t17 = (KEY_OUT_TOT_NO_BOLTS, KEY_OUT_DISP_TOT_NO_BOLTS, TYPE_TEXTBOX,
               self.number_bolts if flag else '', True)
        out_list.append(t17)

        t11 = (KEY_PK_PLTHK, KEY_DISP_PK_PLTHK, TYPE_TEXTBOX,
               self.packing_plate_thickness if flag else '', True)
        out_list.append(t11)

        t18 = (KEY_OUT_ROW_PROVIDED, KEY_OUT_DISP_ROW_PROVIDED, TYPE_TEXTBOX,
               self.rows if flag else '', True)
        out_list.append(t18)

        t19 = (KEY_OUT_COL_PROVIDED, KEY_OUT_DISP_COL_PROVIDED, TYPE_TEXTBOX,
               self.cols if flag else '', True)
        out_list.append(t19)

        t29 = (KEY_UTILIZATION_RATIO, KEY_DISP_UTILIZATION_RATIO, TYPE_TEXTBOX,
               self.utilization_ratio if flag else '', True)
        out_list.append(t29)

        t30 = (KEY_OUT_DESIGN_FOR, KEY_OUT_DISP_DESIGN_FOR, TYPE_TEXTBOX, self.design_for if flag else '', True)
        out_list.append(t30)

        t31 = (KEY_OUT_BASE_METAL_CAPACITY, KEY_OUT_DISP_BASE_METAL_CAPACITY, TYPE_TEXTBOX,
                round(self.base_metal_capacity_kN, 2) if flag and self.base_metal_capacity_kN is not None else '', True)
        out_list.append(t31)

        t32 = (KEY_OUT_BASE_METAL_UTILIZATION, KEY_OUT_DISP_BASE_METAL_UTILIZATION, TYPE_TEXTBOX,
                self.utilization_breakdown.get('base_metal') if flag and self.utilization_breakdown else '', True)
        out_list.append(t32)

        t33 = (KEY_OUT_BOLT_UTILIZATION, KEY_OUT_DISP_BOLT_UTILIZATION, TYPE_TEXTBOX,
                self.utilization_breakdown.get('bolt') if flag and self.utilization_breakdown else '', True)
        out_list.append(t33)

        t20 = (KEY_OUT_BOLT_CONN_LEN, KEY_OUT_DISP_BOLT_CONN_LEN, TYPE_TEXTBOX,
               self.len_conn if flag else '', True)
        out_list.append(t20)

        t28 = (KEY_OUT_LENGTH_COVER_PLATE, KEY_OUT_DISP_LENGTH_COVER_PLATE, TYPE_TEXTBOX,
               self.cover_plate_length if flag else '', True)
        out_list.append(t28)

        # Populate Hover Dict (Butt Joint Bolted)
        self.hover_dict["Plate 1"] = (
            f"<b>Plate 1</b><br>"
            f"Width: {round(float(self.plate1.height), 2) if flag else ''} mm<br>"
            f"Thickness: {round(float(self.plate1.thickness_provided), 2) if flag and self.plate1.thickness_provided else ''} mm"
        )

        self.hover_dict["Plate 2"] = (
            f"<b>Plate 2</b><br>"
            f"Width: {round(float(self.plate2.height), 2) if flag else ''} mm<br>"
            f"Thickness: {round(float(self.plate2.thickness_provided), 2) if flag and self.plate2.thickness_provided else ''} mm"
        )

        self.hover_dict["Cover Plate"] = (
            f"<b>Cover Plate</b><br>"
            f"Length: {round(float(self.platec.length), 2) if flag and self.platec.length else ''} mm<br>"
            f"Width: {round(float(self.platec.height), 2) if flag else ''} mm<br>"
            f"Thickness: {round(float(self.platec.thickness_provided), 2) if flag and self.platec.thickness_provided else ''} mm"
        )

        # Packing plate - only show if thickness > 0
        packing_thk = getattr(self, 'packing_plate_thickness', 0.0)
        if flag and packing_thk > 0:
            self.hover_dict["Packing Plate"] = (
                f"<b>Packing Plate</b><br>"
                f"Width: {round(float(self.platec.height), 2)} mm<br>"
                f"Thickness: {round(float(packing_thk), 2)} mm"
            )
        else:
            self.hover_dict["Packing Plate"] = (
                f"<b>Packing Plate</b><br>"
                f"Not required for this configuration"
            )

        self.hover_dict["Bolt"] = (
            f"<b>Bolts</b><br>"
            f"Grade: {self.bolt.bolt_grade_provided if flag else ''}<br>"
            f"Diameter: {int(self.bolt.bolt_diameter_provided) if flag else ''} mm<br>"
            f"No. of Bolts: "
            f"{self.number_bolts if flag else ''}"
        )
        return out_list

    @staticmethod
    def module_name():
        return KEY_DISP_BUTTJOINTBOLTED

    def get_3d_components(self):
        """Get 3D components for visualization"""
        components = []
        t1 = ('Model', self.call_3DModel)
        components.append(t1)
        t2 = ('Plate 1', self.call_3DPlate1)
        components.append(t2)
        t3 = ('Plate 2', self.call_3DPlate2)
        components.append(t3)
        t4 = ('Cover Plate', self.call_3DCoverPlate)
        components.append(t4)
        t5 = ('Bolts', self.call_3DBolt)
        components.append(t5)
        return components

    def call_3DModel(self, ui, bgcolor):
        from PySide6.QtWidgets import QCheckBox
        for chkbox in ui.cad_comp_widget.children():
            if chkbox.objectName() == 'Model':
                continue
            if isinstance(chkbox, QCheckBox):
                chkbox.setChecked(False)
        ui.commLogicObj.display_3DModel("Model", bgcolor)

    def call_3DPlate1(self, ui, bgcolor):
        from PySide6.QtWidgets import QCheckBox
        for chkbox in ui.cad_comp_widget.children():
            if chkbox.objectName() == 'Plate 1':
                continue
            if isinstance(chkbox, QCheckBox):
                chkbox.setChecked(False)
        ui.commLogicObj.display_3DModel('Plate 1', bgcolor)

    def call_3DPlate2(self, ui, bgcolor):
        from PySide6.QtWidgets import QCheckBox
        for chkbox in ui.cad_comp_widget.children():
            if chkbox.objectName() == 'Plate 2':
                continue
            if isinstance(chkbox, QCheckBox):
                chkbox.setChecked(False)
        ui.commLogicObj.display_3DModel('Plate 2', bgcolor)
    
    def call_3DCoverPlate(self, ui, bgcolor):
        from PySide6.QtWidgets import QCheckBox
        for chkbox in ui.cad_comp_widget.children():
            if chkbox.objectName() == 'Cover Plate':
                continue
            if isinstance(chkbox, QCheckBox):
                chkbox.setChecked(False)
        ui.commLogicObj.display_3DModel('Cover Plate', bgcolor)

    def call_3DBolt(self, ui, bgcolor):
        from PySide6.QtWidgets import QCheckBox
        for chkbox in ui.cad_comp_widget.children():
            if chkbox.objectName() == 'Bolts':
                continue
            if isinstance(chkbox, QCheckBox):
                chkbox.setChecked(False)
        ui.commLogicObj.display_3DModel('Bolts', bgcolor)

    @staticmethod
    def create_placeholder_files():
        """Create placeholder files for 3D visualization if they don't exist"""
        try:
            # The folder the report images are rendered into and read from
            from osdag_core.utils.user_paths import IMAGES_DIR
            images_dir = str(IMAGES_DIR)

            # Create directory if it doesn't exist
            os.makedirs(images_dir, exist_ok=True)

            # Create empty files
            image_files = ['3d.png', 'top.png', 'front.png', 'side.png']
            for filename in image_files:
                filepath = os.path.join(images_dir, filename)
                if not os.path.exists(filepath):
                    with open(filepath, 'w') as f:
                        pass
                    print(f"Created placeholder file: {filepath}")

        except Exception as e:
            print(f"Warning: Could not create placeholder files: {str(e)}")

    def func_for_validation(self, design_dictionary):

        all_errors = []
        "check valid inputs and empty inputs in input dock"
        self.design_status = False
        flag = False
        flag1 = False
        flag2 = False

        option_list = self.input_values()
        missing_fields_list = []

        # print(f'\n func_for_validation option list = {option_list}'
        #       f'\n  design_dictionary {design_dictionary}')

        for option in option_list:
            if option[2] == TYPE_TEXTBOX:
                if design_dictionary[option[0]] == '':

                    missing_fields_list.append(option[1])
                else:
                    if option[2] == TYPE_TEXTBOX and option[0] == KEY_PLATE_WIDTH:

                        if float(design_dictionary[option[0]]) <= 0.0:
                            error = "Input value(s) cannot be equal or less than zero."
                            all_errors.append(error)
                        else:
                            flag1 = True

                    if option[2] == TYPE_TEXTBOX and option[0] == KEY_AXIAL_FORCE:

                        if math.isclose(float(design_dictionary[option[0]]), 0.0, abs_tol=1e-9):
                            error = "Input value for Axial Force must be non-zero."
                            all_errors.append(error)
                        else:
                            flag2 = True
            else:
                pass


        if len(missing_fields_list) > 0:
            error = self.generate_missing_fields_error_string(missing_fields_list)
            all_errors.append(error)
        else:
            flag = True

        print(f'flag = {flag}, flag1 = {flag1}, flag2 = {flag2}')
        if flag  and flag1 and flag2:
            self.set_input_values(design_dictionary)
        else:
            return all_errors

    def set_input_values(self, design_dictionary):
        """Initialize components required for butt joint design as per IS 800:2007"""

        design_dictionary_with_defaults = design_dictionary.copy()
        for key in (KEY_SHEAR, KEY_AXIAL, KEY_MOMENT):
            if key not in design_dictionary_with_defaults:
                design_dictionary_with_defaults[key] = 0.0

        super(ButtJointBolted, self).set_input_values(design_dictionary_with_defaults)

        self.module = design_dictionary[KEY_MODULE]
        self.mainmodule = KEY_DISP_BUTTJOINTBOLTED
        self.main_material = design_dictionary[KEY_MATERIAL]

        # self.design_for = design_dictionary.get(KEY_DESIGN_FOR, 'Tension')
        axial_input = design_dictionary.get(
            KEY_AXIAL_FORCE,
            design_dictionary.get(KEY_AXIAL,
                                  design_dictionary.get(KEY_TENSILE_FORCE, 0)))
        axial_value = float(axial_input)
        if axial_value < 0:
            self.design_for = 'Compression'
        else:
            self.design_for = 'Tension'
        self.axial_force_kN = abs(axial_value)
        self.axial_force = self.axial_force_kN * 1000.0
        # Legacy naming issue
        self.tensile_force = self.axial_force_kN  # legacy naming in downstream methods

        self.width = design_dictionary[KEY_PLATE_WIDTH]

        # Initialize plates with material properties
        self.plate1 = Plate(thickness=[design_dictionary[KEY_PLATE1_THICKNESS]],
                        material_grade=design_dictionary[KEY_MATERIAL],
                        width=design_dictionary[KEY_PLATE_WIDTH])
        self.plate2 = Plate(thickness=[design_dictionary[KEY_PLATE2_THICKNESS]],
                            material_grade=design_dictionary[KEY_MATERIAL],
                            width=design_dictionary[KEY_PLATE_WIDTH])

        # Calculate cover plate thickness as per Cl. 10.2.4.2
        plate1_thk = float(design_dictionary[KEY_PLATE1_THICKNESS])
        plate2_thk = float(design_dictionary[KEY_PLATE2_THICKNESS])
        Tmin = min(plate1_thk, plate2_thk)
        cover_plate_type_str = design_dictionary[KEY_COVER_PLATE]
        self.cover_plate_type = cover_plate_type_str  # Store for CAD generation

        available_thicknesses = [float(thk) for thk in PLATE_THICKNESS_SAIL]
        if "double" in cover_plate_type_str.lower():
            self.planes = 2
            # Double cover plate: each plate area ≥ A_main/2 (load shared equally); 5/8 × Tmin
            # Reference: Indian Machine Design practice (IBR); validate against IS 800:2007 Cl. 10.1
            Tcp = math.ceil((5.0 / 8.0) * Tmin)
            self.calculated_cover_plate_thickness = min(
                [thk for thk in available_thicknesses if thk >= Tcp],
                default=Tcp
            )

            # Packing plate as per IS 800:2007 Cl. 10.3.3.3; only when user preference is 'Yes'
            use_packing = design_dictionary.get(KEY_DP_DETAILING_PACKING_PLATE, 'Yes') == 'Yes'
            if use_packing and abs(plate1_thk - plate2_thk) > 0.001:
                self.packing_plate_thickness = abs(plate1_thk - plate2_thk)
                if self.packing_plate_thickness > 6.0:
                    # β_pkg = 1 - 0.0125*t_pkg per IS 800:2007 Cl. 10.3.3.3
                    self.beta_pkg = (1.0 - 0.0125 * self.packing_plate_thickness)
                else:
                    self.beta_pkg = 1.0
            else:
                self.packing_plate_thickness = 0.0
                self.beta_pkg = 1.0

        elif "single" in cover_plate_type_str.lower():
            self.planes = 1
            # Single cover plate: plate area ≥ A_main (full load alone); 9/8 × Tmin
            # Reference: Indian Machine Design practice (IBR); validate against IS 800:2007 Cl. 10.1
            Tcp = math.ceil((9.0 / 8.0) * Tmin)
            self.calculated_cover_plate_thickness = min(
                [thk for thk in available_thicknesses if thk >= Tcp],
                default=Tcp
            )
            self.packing_plate_thickness = 0.0
            self.beta_pkg = 1.0

        else:
            self.planes = 1
            Tcp = Tmin
            self.calculated_cover_plate_thickness = min(
                [thk for thk in available_thicknesses if thk >= Tcp],
                default=Tcp
            )
            self.packing_plate_thickness = 0.0
            self.beta_pkg = 1.0

        self.platec = Plate(thickness=[self.calculated_cover_plate_thickness],
                            material_grade=design_dictionary[KEY_MATERIAL],
                            width=design_dictionary[KEY_PLATE_WIDTH])

        # Initialize bolt with properties
        self.bolt = Bolt(grade=design_dictionary[KEY_GRD],
                        diameter=design_dictionary[KEY_D],
                        bolt_type=design_dictionary[KEY_TYP],
                        bolt_hole_type=design_dictionary[KEY_DP_BOLT_HOLE_TYPE],
                        edge_type=design_dictionary[KEY_DP_DETAILING_EDGE_TYPE],
                        mu_f=design_dictionary.get(KEY_DP_BOLT_SLIP_FACTOR, None))



        # Initialize other parameters
        self.count = 0
        self.slip_res = None
        self.yield_stress = None
        self.cap_red = False
        self.bolt_dia_grade_status = False
        self.dia_available = False
        self.final_pitch = 0
        self.final_end_dist = 0
        self.final_edge_dist = 0
        self.final_gauge = 0
        self.rows = 0
        self.cols = 0
        self.len_conn = 0
        self.max_gauge_round = 0
        self.max_pitch_round = 0
        self.utilization_ratio = 0
        self.bij = 0
        self.blg = 0
        self.cover_plate = design_dictionary[KEY_COVER_PLATE]

        # Start bolt selection process
        self.select_bolt_dia_and_grade(design_dictionary)

    def select_bolt_dia_and_grade(self,design_dictionary):
        self.dia_available = False
        self.bolt_dia_grade_status = False

        if not self.bolt.bolt_diameter or not self.bolt.bolt_grade:
            self.logger.error("No customized bolt diameters or grades provided.")
            self.design_status = False
            return

        if isinstance(self.plate1.thickness, list):
            self.plate1thk = self.plate1.thickness[0]

        if isinstance(self.plate2.thickness, list):
            self.plate2thk = self.plate2.thickness[0]

        self.bolt_conn_plates_t_fu_fy = []
        self.bolt_conn_plates_t_fu_fy.append((float(self.plate1thk), self.plate1.fu, self.plate1.fy))
        self.bolt_conn_plates_t_fu_fy.append((float(self.plate2thk), self.plate2.fu, self.plate2.fy))

        if float(self.plate1thk) < float(self.plate2thk):
            self.plate = self.plate1
            self.pltthk = float(self.plate1thk)
            self.yield_stress = self.plate1.fy
        else:
            self.plate = self.plate2
            self.pltthk = float(self.plate2thk)
            self.yield_stress = self.plate2.fy

        # Add maximum iterations to prevent infinite loops
        max_diameter_iterations = len(self.bolt.bolt_diameter)
        max_grade_iterations = len(self.bolt.bolt_grade)
        diameter_iterations = 0
        grade_iterations = 0

        for self.bolt.bolt_diameter_provided in self.bolt.bolt_diameter:
            diameter_iterations += 1
            if diameter_iterations > max_diameter_iterations:
                self.logger.error("Maximum diameter iterations reached. No suitable bolt diameter found.")
                self.design_status = False
                return

            if 8 * float(self.bolt.bolt_diameter_provided) > (float(self.plate1thk) + float(self.plate2thk)):
                self.dia_available = True

                for self.bolt.bolt_grade_provided in self.bolt.bolt_grade:
                    grade_iterations += 1
                    if grade_iterations > max_grade_iterations:
                        self.logger.error("Maximum grade iterations reached. No suitable bolt grade found.")
                        self.design_status = False
                        return

                    try:
                        self.bolt.calculate_bolt_spacing_limits(bolt_diameter_provided=float(self.bolt.bolt_diameter_provided),
                                                            conn_plates_t_fu_fy=self.bolt_conn_plates_t_fu_fy,n=self.planes)

                        self.bolt.min_pitch_round = min(self.bolt.min_pitch_round, 2.5 * float(self.bolt.bolt_diameter_provided))
                        self.bolt.min_gauge_round = min(self.bolt.min_gauge_round, 2.5 * float(self.bolt.bolt_diameter_provided))

                        if design_dictionary[KEY_DP_DETAILING_EDGE_TYPE] == 'Sheared or hand flame cut':
                            self.bolt.min_edge_dist_round = round(max(1.7 * float(self.bolt.bolt_diameter_provided),self.bolt.min_edge_dist_round),0)
                            self.bolt.min_end_dist_round = round(max(1.7 * float(self.bolt.bolt_diameter_provided),self.bolt.min_end_dist_round),0)
                        else:
                            self.bolt.min_edge_dist_round = round(max(1.5 * float(self.bolt.bolt_diameter_provided),self.bolt.min_edge_dist_round),0)
                            self.bolt.min_end_dist_round = round(max(1.5 * float(self.bolt.bolt_diameter_provided),self.bolt.min_end_dist_round),0)

                        self.max_pitch_round = self.max_gauge_round = min(32 * self.pltthk , 300)

                        self.bolt.max_edge_dist_round = self.bolt.max_end_dist_round = round(min(self.bolt.max_edge_dist_round , 12 * self.pltthk * ((250 / self.yield_stress)** 0.5 )),0)
                        self.bolt.calculate_bolt_capacity(bolt_diameter_provided=float(self.bolt.bolt_diameter_provided),
                                                  bolt_grade_provided=float(self.bolt.bolt_grade_provided),
                                                  conn_plates_t_fu_fy=self.bolt_conn_plates_t_fu_fy,
                                                  n_planes=self.planes, e=float(self.bolt.min_end_dist_round),
                                                  p=float(self.bolt.min_pitch_round))

                        num_bolts = float(self.tensile_force) / ( self.bolt.bolt_capacity / 1000)
                        
                        #if num_bolts <= 2:
                        #    self.bolt_dia_grade_status = True
                        #    break
                        # Accept any valid combination, not just those with <= 2 bolts
                        self.bolt_dia_grade_status = True
                        break   

                    except Exception as e:
                        self.logger.error(f"Error in bolt calculations: {str(e)}")
                        continue

                if self.bolt_dia_grade_status == True:
                    break

        if self.dia_available == False:
            self.design_status = False
            self.logger.warning(" : The combined thickness ({} mm) exceeds the allowable large grip limit check (of {} mm) for the minimum available "
                           "bolt diameter of {} mm [Ref. Cl.10.3.3.2, IS 800:2007]."
                           .format((float(self.plate1thk) + float(self.plate2thk)),(8*self.bolt.bolt_diameter[-1]),self.bolt.bolt_diameter[-1]))
            self.logger.error(": Design is not safe. \n ")
            self.logger.info(" :=========End Of design===========")
            return

        if not self.bolt_dia_grade_status:
            self.design_status = False
            self.logger.error(": No suitable bolt diameter and grade combination found for the given requirements.")
            self.logger.info(" :=========End Of design===========")
            return

        self.design_status = True
        if self.bolt.bolt_type == 'Bearing Bolt':
            self.bolt.bolt_bearing_capacity = round(float(self.bolt.bolt_bearing_capacity),2)
        self.bolt.bolt_shear_capacity = round(float(self.bolt.bolt_shear_capacity),2)
        self.bolt.bolt_capacity = round(float(self.bolt.bolt_capacity),2)
        self.number_r_c_bolts(design_dictionary,0,0)

    def number_r_c_bolts(self,design_dictionary,count=0,hit=0):
        """
        Calculate bolt layout (rows x cols) using row-first increment algorithm.
        
        Per IS 800:2007:
        - min_pitch/gauge: Cl. 10.2.2 (2.5d)
        - min_edge_dist: Cl. 10.2.4.2 (1.7d₀ or 1.5d₀)
        - max_pitch: Cl. 10.2.3.1 (min(32t, 300mm))
        - max_edge_dist: Cl. 10.2.4.3 (12tε)
        
        Bolt layout convention:
        - rows: bolts across width (gauge direction) - min 2 for butt joint
        - cols: bolts along length (pitch direction) - min 2 for butt joint
        - For economical design, rows are incremented first to minimize connection length
        """
        bolt_cap = self.bolt.bolt_capacity
        if self.bolt.bolt_type == TYP_BEARING:
            self.slip_res = 'N/A'
        else:
            self.slip_res = self.bolt.bolt_capacity
            self.bolt.bolt_bearing_capacity = 'N/A'
            self.bolt.bolt_shear_capacity = 'N/A'

        if hit == 0:
            self.number_bolts = float(self.tensile_force) / (bolt_cap / 1000)
        else:
            self.number_bolts += 1

        self.number_bolts = math.ceil(self.number_bolts)
        
        # Minimum bolts for butt joint: 2 (in 2 rows x 1 column arrangement)
        if self.number_bolts < 2:
            self.number_bolts = 2

        # === ROW-FIRST LAYOUT ALGORITHM ===
        # Step 1: Calculate available width for bolts (after deducting edge distances)
        min_edge_dist = self.bolt.min_edge_dist_round
        min_gauge = self.bolt.min_gauge_round
        plate_width = float(self.width)

        available_width = plate_width - 2 * min_edge_dist

        # Step 2: Check if plate width is sufficient for minimum 2 rows
        min_required_width = 2 * min_edge_dist + min_gauge
        if plate_width < min_required_width:
            self.design_status = False
            self.logger.error(f": Width ({plate_width} mm) is too small. Minimum required width is {min_required_width} mm for 2 rows")
            self.logger.info(" :=========End Of design===========")
            return

        # Step 3: Calculate maximum bolts that can fit across width (rows in gauge direction)  
        if available_width >= min_gauge:
            max_bolts_per_row = int(available_width / min_gauge) + 1
        else:
            max_bolts_per_row = 1

        # Ensure at least 2 bolts per row for butt joint
        if max_bolts_per_row < 2:
            self.design_status = False
            self.logger.error(f": Width ({plate_width} mm) is too small for minimum 2 rows.")
            self.logger.info(" :=========End Of design===========")
            return

        # Step 4: Row-first increment algorithm for economical design
        # Start with minimum: 2 columns (along length), and fill rows first
        self.cols = 1  # Minimum 1 column for butt joint
        self.rows = min(math.ceil(self.number_bolts / self.cols), max_bolts_per_row)
        
        # Ensure at least 2 rows
        if self.rows < 2:
            self.rows = 2
        
        # If more bolts needed, add columns (along length) while keeping rows maxed
        while self.rows * self.cols < self.number_bolts:
            if self.rows < max_bolts_per_row:
                # First try to add more rows (across width)
                self.rows += 1
            else:
                # If rows maxed out, add a column
                self.cols += 1
                # Redistribute rows for this new column count
                self.rows = math.ceil(self.number_bolts / self.cols)
                if self.rows > max_bolts_per_row:
                    self.rows = max_bolts_per_row
                # Ensure at least 2 rows
                if self.rows < 2:
                    self.rows = 2

        # Update actual number of bolts
        self.number_bolts = self.rows * self.cols

        # Enforce minimum for butt joint: 2 rows x 1 column
        if self.rows < 2:
            self.rows = 2
        if self.cols < 1:
            self.cols = 1
        self.number_bolts = self.rows * self.cols

        # Calculate connection length (determined by columns along pitch direction)
        # Connection length represents the physical length of the bolt group on one side of the joint line.
        # Reference: Symmetrical layout rules. N. Subramanian, Design of Steel Structures, Sec. 3.8 / Fig 3.20.
        if self.cols > 1:
            self.len_conn = (self.cols - 1) * self.bolt.min_pitch_round + 2 * self.bolt.min_end_dist_round
        else:
            self.len_conn = 2 * self.bolt.min_end_dist_round

        # Cover plate length spans symmetrically across the joint.
        # Formula: L_cp = 2 * L_conn
        # Reference: Symmetrical cover plate design. N. Subramanian, Design of Steel Structures, Sec. 3.8 / Fig 3.20.
        self.cover_plate_length = 2 * self.len_conn

        if self.number_bolts >= 2 and count == 0:
            self.design_status = True
            self.check_capacity_reduction_1(design_dictionary)
        elif self.number_bolts >= 2 and count == 1:
            self.design_status = True
            self.final_formatting(design_dictionary)
        else:
            self.design_status = False
            self.logger.error(": Number of min bolts not satisfied. \n ")
            self.logger.info(" :=========End Of design==========")

    def check_capacity_reduction_1(self,design_dictionary):
        """Long joint reduction as per Cl. 10.3.3.1 of IS 800:2007"""
        if self.number_bolts > 2:
            lj = (self.rows - 1)*self.bolt.min_pitch_round
            if lj > 15 * self.bolt.bolt_diameter_provided:
                # βlj calculation as per Eq. 3.7
                self.bij = 1.075 - (lj / (200 * self.bolt.bolt_diameter_provided))
                self.bij = max(0.75, min(1.0, self.bij))

        if self.bij >= 0.75 and self.bij <= 1.0:
            self.cap_red = True
            if self.bolt.bolt_type == TYP_BEARING:
                self.bolt.bolt_shear_capacity = self.bolt.bolt_shear_capacity * self.bij
                self.bolt.bolt_capacity = min(self.bolt.bolt_shear_capacity, self.bolt.bolt_bearing_capacity)
            else:
                self.bolt.bolt_capacity = self.bolt.bolt_capacity * self.bij
                self.slip_res = self.bolt.bolt_capacity

        self.design_status = True
        self.check_capacity_reduction_2(design_dictionary)

    def check_capacity_reduction_2(self,design_dictionary):
        """Large grip reduction as per Cl. 10.3.3.2 of IS 800:2007"""
        self.cap_red = False

        lg = self.plate1thk + self.plate2thk
        if lg > 5 * self.bolt.bolt_diameter_provided:
            # βlg calculation as per Eq. 3.8
            self.blg = 8 / (3 + (lg/self.bolt.bolt_diameter_provided))
            self.blg = max(0.0, min(1.0, self.blg))

        if self.blg < self.bij and self.blg != 0:
            self.cap_red = True
            if self.bolt.bolt_type == TYP_BEARING:
                self.bolt.bolt_shear_capacity = self.bolt.bolt_shear_capacity * self.blg
                self.bolt.bolt_capacity = min(self.bolt.bolt_shear_capacity, self.bolt.bolt_bearing_capacity)
            else:
                self.bolt.bolt_capacity = self.bolt.bolt_capacity * self.blg
                self.slip_res = self.bolt.bolt_capacity

            # Continue design with reduced capacity - recursion limit handled in number_r_c_bolts
            self.number_r_c_bolts(design_dictionary,1,0)
        else:
            self.design_status = True
            self.final_formatting(design_dictionary)

    def final_formatting(self,design_dictionary):
        """Final checks and formatting as per IS 800:2007"""
        # Handle single ROW case (width-wise)
        # rows = bolts across width (gauge direction)
        if self.rows <= 1:
            self.final_gauge = 0  # No gauge distance needed for single row
            self.final_pitch = self.bolt.min_pitch_round
            
            # Edge distance is half of plate width
            self.final_edge_dist = float(self.width) / 2.0
            self.final_end_dist = self.bolt.min_end_dist_round
                 
            self.design_status = True
            
        else:
            self.final_pitch = self.bolt.min_pitch_round
            
            # Calculate gauge based on min edge distance
            # rows = bolts across width, so (rows-1) gauge spaces
            gauge_dist = (float(self.width) - 2*self.bolt.min_edge_dist_round)/(self.rows - 1)

            # Check minimum gauge per IS 800:2007 Cl 10.2.2: min = 2.5d
            if gauge_dist < self.bolt.min_gauge_round:
                # Plate too narrow for 2+ rows - reduce to single row
                self.logger.warning(f": Plate width ({self.width}mm) insufficient for {self.rows} rows "
                                   f"with min gauge ({self.bolt.min_gauge_round}mm). Reducing to 1 row.")
                self.rows = 1
                self.cols = self.number_bolts  # All bolts in single row
                self.final_gauge = 0
                self.final_edge_dist = float(self.width) / 2.0
                self.final_end_dist = self.bolt.min_end_dist_round
                # Recalculate connection length for single row
                self.len_conn = (self.cols - 1) * self.bolt.min_pitch_round + 2 * self.bolt.min_end_dist_round
                self.cover_plate_length = 2 * self.len_conn
                self.design_status = True
            # Check maximum gauge as per Cl. 10.2.3.1
            elif gauge_dist > self.max_gauge_round:
                self.final_gauge = self.max_gauge_round
                # Recalculate edge distance
                edge_dist = (float(self.width) - ((self.rows - 1)*self.final_gauge))/2
                
                if edge_dist > self.bolt.max_edge_dist_round:
                     self.design_status = False
                     self.number_r_c_bolts(design_dictionary,0,1)
                     return
                else:
                     self.final_edge_dist = edge_dist
                     self.final_end_dist = self.bolt.min_end_dist_round
                     self.design_status = True
            else:
                self.final_gauge = gauge_dist
                self.final_edge_dist = self.bolt.min_edge_dist_round
                self.final_end_dist = self.bolt.min_end_dist_round
                self.design_status = True

        if self.design_status:
            # Convert capacities to kN
            if self.bolt.bolt_type == 'Bearing Bolt':
                self.bolt.bolt_shear_capacity = self.bolt.bolt_shear_capacity/ 1000
                self.bolt.bolt_bearing_capacity = self.bolt.bolt_bearing_capacity / 1000
                self.bolt.bolt_bearing_capacity = round(self.bolt.bolt_bearing_capacity, 2)
                self.bolt.bolt_shear_capacity = round(self.bolt.bolt_shear_capacity, 2)
                self.bolt.bolt_capacity = self.bolt.bolt_capacity / 1000
                self.bolt.bolt_capacity = round(self.bolt.bolt_capacity, 2)
            else:
                self.slip_res = self.slip_res / 1000
                self.slip_res = round(self.slip_res, 2)
                self.bolt.bolt_capacity = self.bolt.bolt_capacity / 1000
                self.bolt.bolt_capacity = round(self.bolt.bolt_capacity, 2)

            # Calculate utilization ratio
            bolt_capacity_kN = self.bolt.bolt_capacity
            bolt_capacity_total = bolt_capacity_kN * self.number_bolts if bolt_capacity_kN else 0.0
            if bolt_capacity_total <= 0:
                self.logger.error(": Bolt capacity is zero. Increase bolt size/grade or adjust layout.")
                self.design_status = False
                self.design_error = "Bolt capacity is zero."
                return
            bolt_util = self.axial_force_kN / bolt_capacity_total

            if not self.check_base_metal_strength():
                return

            if not self.base_metal_capacity_kN or self.base_metal_capacity_kN <= 0:
                self.logger.error(": Base metal capacity is zero or undefined. Check plate selection.")
                self.design_status = False
                self.design_error = "Base metal capacity is zero or undefined."
                return

            base_util = self.axial_force_kN / self.base_metal_capacity_kN

            def _format_util(value, decimals=3):
                if math.isinf(value) or math.isnan(value):
                    return 'Inf'
                return round(value, decimals)

            overall_util = max(bolt_util, base_util)
            self.utilization_breakdown = {
                'bolt': _format_util(bolt_util),
                'base_metal': _format_util(base_util)
            }

            if math.isinf(overall_util) or math.isnan(overall_util):
                self.utilization_ratio = 'Inf'
            else:
                self.utilization_ratio = round(overall_util, 2)

            # Check if utilization ratio is less than 1 for valid design
            if overall_util >= 1:
                self.design_status = False
                governing = "bolt" if bolt_util >= base_util else "plate (base metal)"
                self.design_error = f"Utilization ratio >= 1.0; governed by insufficient {governing} capacity."
                self.logger.error(": Utilization ratio is greater than or equal to 1. Design is not safe.")
                self.logger.error(f": Design unsafe — governed by insufficient {governing} capacity "
                                  f"(UR_bolt = {_format_util(bolt_util)}, UR_plate = {_format_util(base_util)}).")
                self.logger.info(" :=========End Of design===========")
                return

            # Round final values
            self.final_gauge = round(self.final_gauge,0)
            self.final_pitch = round(self.final_pitch,0)
            print("FINAL FINAL",self.bolt)
            print("Final Edge/End/Gauge/Pitch",self.final_edge_dist,self.final_end_dist,self.final_gauge,self.final_pitch)
            print("Max and min end edge dist ",self.bolt.max_end_dist_round, self.bolt.min_end_dist_round, self.bolt.max_edge_dist_round, self.bolt.min_edge_dist_round)
            print("Max min gauge pitch dist",self.max_gauge_round,self.bolt.min_gauge_round, self.max_pitch_round, self.bolt.min_pitch_round)

            # Set plate dimensions for hover_dict display
            # plate length = connection length (along the bolt pitch direction)
            # plate height = plate width (perpendicular to pitch direction)
            plate_length = self.len_conn
            plate_width = float(self.width)
            
            # Plate 1 dimensions
            self.plate1.length = plate_length
            self.plate1.height = plate_width
            self.plate1.thickness_provided = float(self.plate1thk)
            
            # Plate 2 dimensions
            self.plate2.length = plate_length
            self.plate2.height = plate_width
            self.plate2.thickness_provided = float(self.plate2thk)
            
            # Cover plate dimensions
            self.platec.length = self.cover_plate_length
            self.platec.height = plate_width
            self.platec.thickness_provided = float(self.calculated_cover_plate_thickness)
            
            # Store bolt layout on platec for bolt count display
            self.platec.bolts_one_line = self.rows
            self.platec.bolt_line = self.cols
            
            # Store spacing values on main plate for output compatibility
            self.plate.pitch_provided = self.final_pitch
            self.plate.gauge_provided = self.final_gauge
            self.plate.edge_dist_provided = self.final_edge_dist
            self.plate.end_dist_provided = self.final_end_dist

    def check_base_metal_strength(self):
        try:
            self.logger
        except NameError:
            self.logger = logging.getLogger('Osdag')

        self.logger.info(": ============== Base Metal Strength Check ==============")

        plate_thk_min = min(float(self.plate1thk), float(self.plate2thk))
        fy = min(self.plate1.fy, self.plate2.fy)
        fu = min(self.plate1.fu, self.plate2.fu)

        self.gamma_m0 = 1.10
        self.gamma_m1 = 1.25

        self.A_g = plate_thk_min * float(self.width)

        if self.design_for == 'Compression':
            self.T_db = self.A_g * fy / self.gamma_m0
            self.logger.info(f": Design strength of plate in compression = {self.T_db / 1000:.2f} kN [Cl.7.1.2]")
        else:
            n_holes = max(self.cols, 1)
            hole_dia = self.bolt.dia_hole if hasattr(self.bolt, 'dia_hole') else 0.0
            self.n_holes = n_holes          # number of bolt-hole columns; for area report
            self.bolt_hole_dia = hole_dia   # hole diameter used for net area; for area report
            net_width = float(self.width) - n_holes * hole_dia

            if net_width <= 0:
                self.logger.error(": Net width becomes zero/negative after deducting bolt holes. Increase plate width or reduce rows.")
                self.design_status = False
                self.design_error = "Net width insufficient for bolt holes."
                return False

            self.A_n = plate_thk_min * net_width

            T_dg = self.A_g * fy / self.gamma_m0
            # Plates: full cross-section connected via cover plates → no shear lag (IS 800:2007 Cl. 6.3)
            T_dn = 0.9 * self.A_n * fu / self.gamma_m1
            self.T_dg = T_dg
            self.T_dn = T_dn
            self.T_db = min(T_dg, T_dn)

            # Calculate block shear strength - Check critical section
            avg_len = (self.rows - 1) * self.final_pitch + self.final_end_dist
            avn_len = avg_len - (self.rows - 0.5) * hole_dia
            
            atg_width = (self.cols - 1) * self.final_gauge + self.final_edge_dist
            atn_width = atg_width - (self.cols - 0.5) * hole_dia
            
            A_vg = plate_thk_min * avg_len
            A_vn = plate_thk_min * avn_len
            A_tg = plate_thk_min * atg_width
            A_tn = plate_thk_min * atn_width

            T_db_block = IS800_2007.cl_6_4_1_block_shear_strength(A_vg, A_vn, A_tg, A_tn, fu, fy)
            self.T_db = min(self.T_db, T_db_block)
            self.logger.info(f": Design strength of plate in tension = {self.T_db / 1000:.2f} kN [Cl.6.2.2, 6.2.3, 6.3.3]")

        if self.T_db <= 0:
            self.logger.error(": Plate design strength is non-positive. Check input dimensions/material.")
            self.design_status = False
            self.design_error = "Plate design strength is non-positive."
            return False

        self.base_metal_capacity_kN = self.T_db / 1000.0
        return True


    def save_design(self, popup_summary):
        """
        Generate the LaTeX design report for Butt Joint Bolted Connection (Tension/Compression)
        per IS 800:2007.
        """
        try:
            def g(attr, default=None):
                v = getattr(self, attr, default)
                return default if v is None else v

            def f2(x, default=0.0):
                try:
                    return round(float(x), 2)
                except (TypeError, ValueError):
                    return default

            def as_int(x, default=0):
                try:
                    return int(round(float(x)))
                except (TypeError, ValueError):
                    return default

            if not getattr(self, 'design_status', False):
                self.report_input = {
                    KEY_MODULE: "Butt Joint Bolted Connection",
                    KEY_MAIN_MODULE: "Plated Connection",
                    "Design Status": "TITLE",
                    "Status": "Design not completed successfully.",
                }
                self.report_check = []
                self.report_check.append([
                    "SubSection", "Design Status", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
                ])
                self.report_check.append(["Design", "Design not completed successfully.", "", "FAIL"])
                
                Disp_2d_image = []
                Disp_3D_image = "/ResourceFiles/images/3d.png"
                rel_path = os.path.abspath(".").replace("\\", "/")
                fname_no_ext = popup_summary.get("filename", "ButtJointBoltedReport")
                folder = popup_summary.get('folder', './reports')
                os.makedirs(folder, exist_ok=True)
                
                return CreateLatex.save_latex(
                    CreateLatex(), self.report_input, self.report_check,
                    popup_summary, fname_no_ext, rel_path, Disp_2d_image, Disp_3D_image,
                    module=getattr(self, 'module', 'Butt Joint Bolted')
                )

            self.module = g('module', 'Butt Joint Bolted')
            self.mainmodule = 'Plated Connection'
            design_for = str(g('design_for', 'Tension')).strip()
            is_comp = design_for.lower().startswith('c')
            
            plate1_thk = f2(g('plate1thk', g('pltthk', 0.0)), 0.0)
            plate2_thk = f2(g('plate2thk', g('pltthk', 0.0)), 0.0)
            width = f2(g('width', 0.0), 0.0)
            axial_kN = f2(g('axial_force_kN', g('tensile_force', 0.0)), 0.0)
            
            edge_type = getattr(self.bolt, 'edgetype', 'Sheared or hand flame cut')
            bolt_dia_prov = f2(getattr(self.bolt, 'bolt_diameter_provided', 0.0) if hasattr(self, 'bolt') else 0.0, 0.0)
            bolt_grade_prov = f2(getattr(self.bolt, 'bolt_grade_provided', 0.0) if hasattr(self, 'bolt') else 0.0, 0.0)
            bolt_type = getattr(self.bolt, 'bolt_type', VALUE_NOT_APPLICABLE) if hasattr(self, 'bolt') else VALUE_NOT_APPLICABLE
            
            bolt_shear_kN = f2(getattr(self.bolt, 'bolt_shear_capacity', 0.0) if hasattr(self, 'bolt') else 0.0, 0.0)
            bolt_bearing_kN = f2(getattr(self.bolt, 'bolt_bearing_capacity', 0.0) if hasattr(self, 'bolt') else 0.0, 0.0)
            bolt_final_cap = f2(getattr(self.bolt, 'bolt_capacity', 0.0) if hasattr(self, 'bolt') else 0.0, 0.0)
            
            rows = as_int(g('rows', 0), 0)
            cols = as_int(g('cols', 0), 0)
            n_bolts = as_int(g('number_bolts', 0), 0)
            pitch = f2(g('final_pitch', 0.0), 0.0)
            gauge = f2(g('final_gauge', 0.0), 0.0)
            e_dist = f2(g('final_edge_dist', 0.0), 0.0)
            end_d = f2(g('final_end_dist', 0.0), 0.0)  # end distance along load/pitch direction
            
            t_fu_fy_list = getattr(self, 'bolt_conn_plates_t_fu_fy', [])
            if t_fu_fy_list and len(t_fu_fy_list) > 0:
                fu = t_fu_fy_list[0][1] if len(t_fu_fy_list[0]) > 1 else 0
                fy = t_fu_fy_list[0][2] if len(t_fu_fy_list[0]) > 2 else 0
            else:
                fy = g('yield_stress', 0)
                fu = 0

            base_metal_capacity_kN = f2(g('base_metal_capacity_kN', 0.0), 0.0)
            
            A_g          = f2(g('A_g', 0.0), 0.0)
            A_n          = f2(g('A_n', 0.0), 0.0)
            n_holes_disp = int(g('n_holes', max(cols, 1)))
            d_hole_disp  = f2(g('bolt_hole_dia', 0.0), 0.0)
            # self.T_dg/T_dn/T_db are stored in Newtons by check_base_metal_strength();
            # convert to kN for the report (base_metal_capacity_kN is already kN).
            T_dg = f2(g('T_dg', 0.0) / 1000.0, 0.0)
            T_dn = f2(g('T_dn', 0.0) / 1000.0, 0.0)
            T_db = f2(g('T_db', 0.0) / 1000.0, 0.0)
            
            overall_ur = round(g('utilization_ratio', 0.0), 3)

            self.report_input = {
                KEY_MODULE: "Butt Joint Bolted Connection",
                KEY_MAIN_MODULE: "Plated Connection",
                KEY_DISP_DESIGN_FOR: design_for,
                "Thickness of Plate-1 (mm) *": plate1_thk,
                "Thickness of Plate-2 (mm) *": plate2_thk,
                "Width of Plate (mm) *": width,
                "Material *": getattr(self, 'main_material', VALUE_NOT_APPLICABLE),
                "Diameter (mm) *": bolt_dia_prov,
                "Property Class *": bolt_grade_prov,
                "Type *": bolt_type,
                f"{'Tensile' if not is_comp else 'Axial'} Force (kN) *": axial_kN,
                "Additional inputs": "TITLE",
                "Bolt Hole Type": getattr(self.bolt, 'bolt_hole_type', 'Standard'),
                "Edge Preparation Method": edge_type
            }

            # Slip factor is only meaningful for friction-grip (HSFG) bolts; omit for bearing bolts.
            if bolt_type != "Bearing Bolt":
                self.report_input["Slip Factor (μf)"] = getattr(self.bolt, 'mu_f', 'N/A')

            self.report_check = []

            #=============================================================
            #=========== SECTION 1: DESIGN OF COVER PLATES ===============
            #=============================================================
            self.report_check.append([
                "SubSection", "Design of Cover Plates", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])

            # 1.1 Cover Plate Thickness (Cl. 10.5.2.3 and 10.5.2.4 logic adapted)
            t_min = min(plate1_thk, plate2_thk)
            cover_plate_type = str(g('cover_plate_type', 'Double Cover Plate'))
            
            cp_req = Math(inline=True)
            cp_req.append(NoEscape(r'\begin{aligned}'))
            
            if "double" in cover_plate_type.lower():
                # Double cover plate: each plate area ≥ A_main/2 (load shared equally); 5/8 × Tmin
                # Reference: Indian Machine Design practice (IBR); validate against IS 800:2007 Cl. 10.1
                t_req = math.ceil(0.625 * t_min)  # 5/8 * t_min
                cp_req.append(NoEscape(r'\text{For Double Cover Plates:}\\'))
                cp_req.append(NoEscape(r't_{cp, req} &= \frac{5}{8} \cdot t_{\min}\\'))
                cp_req.append(NoEscape(r'&= \frac{5}{8} \times ' + str(t_min) + r'\\'))
                cp_req.append(NoEscape(r'&= ' + str(t_req) + r' \text{ mm}\\'))
            else:  # Single Cover Plate
                # Single cover plate: plate area ≥ A_main (full load alone); 9/8 × Tmin
                # Reference: Indian Machine Design practice (IBR); validate against IS 800:2007 Cl. 10.1
                t_req = math.ceil(1.125 * t_min)  # 9/8 * t_min
                cp_req.append(NoEscape(r'\text{For Single Cover Plate:}\\'))
                cp_req.append(NoEscape(r't_{cp, req} &= \frac{9}{8} \cdot t_{\min}\\'))
                cp_req.append(NoEscape(r'&= \frac{9}{8} \times ' + str(t_min) + r'\\'))
                cp_req.append(NoEscape(r'&= ' + str(t_req) + r' \text{ mm}\\'))

            # IS 800:2007 has no explicit cover-plate-thickness clause; this rule is from
            # standard design practice (reviewer requested the source be shown in the report).
            cp_req.append(NoEscape(r'&[\text{Not in IS 800:2007; ref. N. Subramanian,}\\'))
            cp_req.append(NoEscape(r'&\ \text{Design of Steel Structures / IBR practice}]\\'))
            cp_req.append(NoEscape(r'\end{aligned}'))
            
            t_cp_prov = float(self.calculated_cover_plate_thickness) if hasattr(self, 'calculated_cover_plate_thickness') else t_req
            cp_prov = Math(inline=True)
            cp_prov.append(NoEscape(r't_{cp, prov} = ' + str(t_cp_prov) + r' \text{ mm}'))
            
            cp_status = "PASS" if t_cp_prov >= t_req else "FAIL"
            self.report_check.append(["Cover Plate Thickness", cp_req, cp_prov, cp_status])

            # 1.2 Cover Plate Length
            # Reference: Symmetrical layout rules. N. Subramanian, Design of Steel Structures, Sec. 3.8.
            cp_len_req = Math(inline=True)
            cp_len_req.append(NoEscape(r'\begin{aligned}'))
            cp_len_req.append(NoEscape(r'L_{cp} &= 2 \cdot L_{conn}\\'))
            cp_len_req.append(NoEscape(r'&= 2 \times ' + f'{self.len_conn:.1f}' + r'\\'))
            cp_len_req.append(NoEscape(r'&= ' + f'{self.cover_plate_length:.1f}' + r' \text{ mm}\\'))
            cp_len_req.append(NoEscape(r'&[\text{Ref. N. Subramanian, Sec. 3.8}]'))
            cp_len_req.append(NoEscape(r'\end{aligned}'))
            
            cp_len_prov = Math(inline=True)
            cp_len_prov.append(NoEscape(r'L_{cp, prov} = ' + f'{self.cover_plate_length:.1f}' + r' \text{ mm}'))
            
            self.report_check.append(["Cover Plate Length", cp_len_req, cp_len_prov, "PASS"])

            # 1.3 Packing Plate (Cl. 10.3.3.2)
            packing_thk = float(getattr(self, 'packing_plate_thickness', 0.0))
            if packing_thk > 0:
                pack_req = Math(inline=True)
                pack_req.append(NoEscape(r'\begin{aligned}'))
                pack_req.append(NoEscape(r'\text{Difference in plate thickness:}\\'))
                pack_req.append(NoEscape(r't_{pkg} &= |t_1 - t_2|\\'))
                pack_req.append(NoEscape(r'&= |' + str(plate1_thk) + ' - ' + str(plate2_thk) + '|\\'))
                pack_req.append(NoEscape(r'&= ' + str(packing_thk) + r' \text{ mm}\\'))
                pack_req.append(NoEscape(r'\end{aligned}'))
                
                pack_prov = Math(inline=True)
                pack_prov.append(NoEscape(r't_{pkg, prov} = ' + str(packing_thk) + r' \text{ mm}'))
                
                self.report_check.append(["Packing Plate", pack_req, pack_prov, "INFO"])

            #=============================================================
            #=========== SECTION 2.1: CALCULATING BOLT STRENGTH ==========
            #=============================================================
            self.report_check.append([
                "SubSection", "Calculating Bolt Strength", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])

            d = float(self.bolt.bolt_diameter_provided)
            bolt_grade = float(self.bolt.bolt_grade_provided)
            # fub = first digit of property class x 100 (e.g. 4.6 -> 400, 8.8 -> 800).
            # Use the solver's DB value (IS1367_Part3_2002.get_bolt_fu_fy) as source of truth;
            # fall back to int(grade)*100 (NOT int(grade*100), which wrongly gives 460 for 4.6).
            f_ub = int(getattr(self.bolt, 'bolt_fu', None) or int(bolt_grade) * 100)
            
            plate1_thk_raw = float(self.plate1.thickness[0]) if isinstance(self.plate1.thickness, list) else float(self.plate1.thickness)
            plate2_thk_raw = float(self.plate2.thickness[0]) if isinstance(self.plate2.thickness, list) else float(self.plate2.thickness)
            
            bolt_shank_area = f2(math.pi * d**2 / 4, 0.0)
            
            if hasattr(self.bolt, 'bolt_net_area_provided'):
                bolt_net_area = f2(self.bolt.bolt_net_area_provided, 0.0)
            else:
                bolt_net_area = f2(math.pi * (d - 0.9382 * math.sqrt(d))**2 / 4, 0.0)
            
            gamma_mb = 1.25

            if self.bolt.bolt_type != "Bearing Bolt":
                # ========== FRICTION GRIP TYPE BOLTING (Cl. 10.4.3) ==========
                f_0 = 0.7 * f_ub
                F_o = bolt_net_area * f_0
                mu = float(self.bolt.mu_f) if hasattr(self.bolt, 'mu_f') else 0.3
                n_e = 1  # Number of effective interfaces (single lap joint)
                
                bolt_hole_type_str = str(self.bolt.bolt_hole_type) if hasattr(self.bolt, 'bolt_hole_type') else "Standard"
                d_0 = IS800_2007.cl_10_2_1_bolt_hole_size(d, bolt_hole_type_str)
                
                hole_type_lower = bolt_hole_type_str.lower()
                if "standard" in hole_type_lower:
                    K_h = 1.0
                elif "over" in hole_type_lower or "short" in hole_type_lower:
                    K_h = 0.85
                else:  # long slotted
                    K_h = 0.7

                V_nsf = mu * n_e * K_h * F_o
                gamma_mf = 1.25  # For ultimate load
                V_dsf_theoretical = V_nsf / gamma_mf
                V_dsf_kN_theoretical = V_dsf_theoretical / 1000
                
                slip_req = Math(inline=True)
                slip_req.append(NoEscape(r'\begin{aligned}'))
                slip_req.append(NoEscape(r'V_{dsf} &= \frac{V_{nsf}}{\gamma_{mf}}\\'))
                slip_req.append(NoEscape(r'V_{nsf} &= \mu \cdot n_e \cdot K_h \cdot F_o\\'))
                slip_req.append(NoEscape(r'\mu &= ' + f'{mu:.2f}' + r' \text{ (slip factor)}\\'))
                slip_req.append(NoEscape(r'n_e &= ' + str(n_e) + r' \text{ (interfaces)}\\'))
                slip_req.append(NoEscape(r'K_h &= ' + f'{K_h:.2f}' + r' \text{ (hole factor)}\\'))
                slip_req.append(NoEscape(r'f_0 &= 0.7 f_{ub} = ' + f'{f_0:.1f}' + r' \text{ MPa}\\'))
                slip_req.append(NoEscape(r'A_{nb} &= ' + f'{bolt_net_area:.2f}' + r' \text{ mm}^2\\'))
                slip_req.append(NoEscape(r'F_o &= A_{nb} \times f_0 = ' + f'{F_o:.2f}' + r' \text{ N}\\'))
                slip_req.append(NoEscape(r'V_{nsf} &= ' + f'{mu:.2f}' + r' \times ' + str(n_e) + r' \times ' + f'{K_h:.2f}' + r' \times ' + f'{F_o:.2f}' + r'\\'))
                slip_req.append(NoEscape(r'&= ' + f'{V_nsf:.2f}' + r' \text{ N}\\'))
                slip_req.append(NoEscape(r'V_{dsf} &= \frac{' + f'{V_nsf:.2f}' + r'}{' + str(gamma_mf) + r'} = ' + f'{V_dsf_kN_theoretical:.2f}' + r' \text{ kN}\\'))
                slip_req.append(NoEscape(r'&[\text{Ref. Cl. 10.4.3}]'))
                slip_req.append(NoEscape(r'\end{aligned}'))
                
                self.report_check.append(["Slip Resistance", "", slip_req, ""])

            else:  # Bearing Bolt
                # ========== SHEAR CAPACITY (Cl. 10.3.3) ==========
                # Forward calculation matching the solver (component.Bolt.calculate_bolt_capacity):
                #   V_nsb = f_ub/sqrt(3) * (n_n*A_nb + n_s*A_sb)   [Cl. 10.3.3]
                #   V_dsb(unreduced) = V_nsb / gamma_mb
                #   V_dsb = beta_lj * beta_lg * V_dsb(unreduced)   [Cl. 10.3.3.1 / 10.3.3.2]
                # The solver's reduced value (bolt_shear_kN) is the source of truth shown last.
                n_n = self.planes if hasattr(self, 'planes') else 1
                n_s = 0
                A_nb = f2(getattr(self.bolt, 'bolt_net_area', bolt_net_area), bolt_net_area)

                V_nsb_kN = (f_ub / math.sqrt(3.0)) * (n_n * A_nb + n_s * bolt_shank_area) / 1000.0
                V_dsb_unreduced_kN = V_nsb_kN / gamma_mb
                V_dsb_kN = bolt_shear_kN  # final, reduced by beta_lj/beta_lg (source of truth)

                shear_req = Math(inline=True)
                shear_req.append(NoEscape(r'\begin{aligned}\\'))
                shear_req.append(NoEscape(r'V_{nsb} &= \frac{f_{ub}}{\sqrt{3}} \cdot (n_n \cdot A_{nb} + n_s \cdot A_{sb})\\'))
                shear_req.append(NoEscape(r'&= \frac{' + str(f_ub) + r'}{\sqrt{3}} \times (' + str(n_n) + r' \times ' + f'{A_nb:.2f}' + r')\\'))
                shear_req.append(NoEscape(r'&= ' + f'{V_nsb_kN:.2f}' + r' \text{ kN}\\\\'))
                shear_req.append(NoEscape(r'V_{dsb} &= \frac{V_{nsb}}{\gamma_{mb}} = \frac{' + f'{V_nsb_kN:.2f}' + r'}{' + f'{gamma_mb:.2f}' + r'}\\'))
                shear_req.append(NoEscape(r'&= ' + f'{V_dsb_unreduced_kN:.2f}' + r' \text{ kN}\\\\'))
                shear_req.append(NoEscape(r'V_{dsb,\,red} &= \beta_{lj} \cdot \beta_{lg} \cdot V_{dsb}\\'))
                shear_req.append(NoEscape(r'&= ' + f'{V_dsb_kN:.2f}' + r' \text{ kN}\\'))
                shear_req.append(NoEscape(r'&[\text{Ref. Cl. 10.3.3; reductions below}]'))
                shear_req.append(NoEscape(r'\end{aligned}'))

                self.report_check.append(["Shear Capacity", "", shear_req, ""])

                # ========== BEARING CAPACITY (Cl. 10.3.4) ==========
                V_dpb_kN = bolt_bearing_kN 
                V_npb = V_dpb_kN * gamma_mb 
                
                t_min = min(plate1_thk_raw, plate2_thk_raw)
                f_u_plate = min(self.plate1.fu, self.plate2.fu)
                
                bolt_hole_type_str = str(self.bolt.bolt_hole_type) if hasattr(self.bolt, 'bolt_hole_type') else "Standard"
                d_0 = IS800_2007.cl_10_2_1_bolt_hole_size(d, bolt_hole_type_str)
                
                e = float(self.final_end_dist) if hasattr(self, 'final_end_dist') and self.final_end_dist > 0 else float(self.bolt.min_end_dist_round)
                p = float(self.final_pitch) if hasattr(self, 'final_pitch') and self.final_pitch > 0 else float(self.bolt.min_pitch_round)
                
                # Calculate kb factor components (always calculate for report display)
                if p > 0:
                    kb_1 = e / (3.0 * d_0)
                    kb_2 = p / (3.0 * d_0) - 0.25
                    kb_3 = f_ub / f_u_plate
                    kb_4 = 1.0
                    kb_calc = min(kb_1, kb_2, kb_3, kb_4)
                else:
                    kb_1 = e / (3.0 * d_0)
                    kb_2 = float('inf')  # Not applicable
                    kb_3 = f_ub / f_u_plate
                    kb_4 = 1.0
                    kb_calc = min(kb_1, kb_3, kb_4)

                if hasattr(self.bolt, 'kb') and self.bolt.kb is not None:
                    k_b = f2(self.bolt.kb, 1.0)
                else:
                    k_b = f2(kb_calc, 1.0)
                
                kb_req = Math(inline=True)
                kb_req.append(NoEscape(r'\begin{aligned}\\'))
                kb_req.append(NoEscape(r'k_b &= \min\left(\frac{e}{3d_0}, \frac{p}{3d_0}-0.25, \frac{f_{ub}}{f_u}, 1.0\right)\\\\'))
                kb_req.append(NoEscape(r'&= \min\left(\frac{' + f'{e:.1f}' + r'}{3 \times ' + f'{d_0:.1f}' + r'}, \frac{' + f'{p:.1f}' + r'}{3 \times ' + f'{d_0:.1f}' + r'}-0.25, \frac{' + str(f_ub) + r'}{' + str(f_u_plate) + r'}, 1.0\right)\\\\'))
                
                if p > 0:
                    kb_req.append(NoEscape(r'&= \min(' + f'{kb_1:.2f}' + r', ' + f'{kb_2:.2f}' + r', ' + f'{kb_3:.2f}' + r', 1.0)\\\\'))
                else:
                    kb_req.append(NoEscape(r'&= \min(' + f'{kb_1:.2f}' + r', ' + f'{kb_3:.2f}' + r', 1.0)\\\\'))
                
                kb_req.append(NoEscape(r'&= ' + f'{k_b:.2f}'))
                kb_req.append(NoEscape(r'\end{aligned}'))
                self.report_check.append(["Kb Factor", "", kb_req, ""])
                
                bearing_req = Math(inline=True)
                bearing_req.append(NoEscape(r'\begin{aligned}\\'))
                bearing_req.append(NoEscape(r'V_{dpb} &= \frac{V_{npb}}{\gamma_{mb}}\\\\'))
                bearing_req.append(NoEscape(r'V_{npb} &= 2.5 \cdot k_b \cdot d \cdot t \cdot f_u\\'))
                bearing_req.append(NoEscape(r'&= 2.5 \times ' + f'{k_b:.3f}' + r' \times ' + f'{d:.1f}' + r' \times ' + f'{t_min:.1f}' + r' \times ' + str(f_u_plate) + r'\\'))
                bearing_req.append(NoEscape(r'&= ' + f'{V_npb:.2f}' + r' \text{ kN}\\\\'))
                bearing_req.append(NoEscape(r'V_{dpb} &= \frac{' + f'{V_npb:.2f}' + r'}{' + f'{gamma_mb:.2f}' + r'}\\'))
                bearing_req.append(NoEscape(r'&= ' + f'{V_dpb_kN:.2f}' + r' \text{ kN}\\'))
                bearing_req.append(NoEscape(r'&[\text{Ref. Cl. 10.3.4}]'))
                bearing_req.append(NoEscape(r'\end{aligned}'))
                
                self.report_check.append(["Bearing Capacity", "", bearing_req, ""])

                V_db_kN = bolt_final_cap
                
                cap_req = Math(inline=True)
                cap_req.append(NoEscape(r'\begin{aligned}'))
                cap_req.append(NoEscape(r'V_{db} &= \min(' + f'{bolt_shear_kN:.2f}' + r', ' + f'{bolt_bearing_kN:.2f}' + r')'+r'\\'))
                cap_req.append(NoEscape(r'&= ' + f'{V_db_kN:.2f}' + r' \text{ kN}'+r'\\'))
                cap_req.append(NoEscape(r'&[\text{Ref. Cl. 10.3.2, IS 800:2007}]'))
                cap_req.append(NoEscape(r'\end{aligned}'))
                
                self.report_check.append(["Bolt Design Capacity", "", cap_req, ""])

            #=======================================================
            #=========== SECTION 2.2: REDUCTION FACTORS ============
            #=======================================================
            self.report_check.append([
                "SubSection", "Reduction Factors", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])

            l_j = (self.rows - 1) * self.final_pitch if self.rows > 1 else 0
            d = self.bolt.bolt_diameter_provided
            
            lj_req = Math(inline=True)
            lj_req.append(NoEscape(r'\begin{aligned}'))
            
            if l_j > 15 * d:
                beta_lj = 1.075 - (l_j / (200 * d))
                beta_lj = max(0.75, min(beta_lj, 1.0))
                lj_req.append(NoEscape(r'\text{Since } l_j &> 15d\\'))
                lj_req.append(NoEscape(r'l_j &= ' + str(l_j) + r' \text{ mm}, \quad 15d = ' + str(15 * d) + r' \text{ mm}\\'))
                lj_req.append(NoEscape(r'\beta_{lj} &= 1.075 - \frac{l_j}{200 \cdot d}\\'))
                lj_req.append(NoEscape(r'&= 1.075 - \frac{' + str(l_j) + r'}{200 \times ' + str(d) + r'}\\'))
                lj_req.append(NoEscape(r'&= ' + f'{1.075 - (l_j / (200 * d)):.3f}' + r'\\'))
                lj_req.append(NoEscape(r'&\text{(but } 0.75 \leq \beta_{lj} \leq 1.0\text{)}\\'))
                lj_req.append(NoEscape(r'\beta_{lj} &= ' + f'{beta_lj:.2f}' + r'\\'))
                lj_status = ""
            else:
                beta_lj = 1.0
                lj_req.append(NoEscape(r'\text{Since } l_j &\leq 15d\\'))
                lj_req.append(NoEscape(r'l_j &= ' + str(l_j) + r' \text{ mm}, \quad 15d = ' + str(15 * d) + r' \text{ mm}\\'))
                lj_req.append(NoEscape(r'\beta_{lj} &= 1.0 \text{ (No reduction)}\\'))
                lj_status = "PASS"
            
            lj_req.append(NoEscape(r'&[\text{Ref. Cl. 10.3.3.1}]'))
            lj_req.append(NoEscape(r'\end{aligned}'))
            
            lj_prov = Math(inline=True)
            lj_prov.append(NoEscape(r'\beta_{lj} = ' + f'{beta_lj:.2f}'))
            
            self.report_check.append(["Long Joint Factor", lj_req, lj_prov, ''])

            l_g = plate1_thk_raw + plate2_thk_raw
            
            lg_req = Math(inline=True)
            lg_req.append(NoEscape(r'\begin{aligned}'))
            
            if l_g > 5 * d:
                beta_lg = (8 * d) / (3 * d + l_g)
                beta_lg = min(beta_lg, beta_lj) if beta_lj else beta_lg
                lg_req.append(NoEscape(r'\text{Since } l_g &> 5d\\'))
                lg_req.append(NoEscape(r'l_g &= ' + str(l_g) + r' \text{ mm}, \quad 5d = ' + str(5 * d) + r' \text{ mm}\\'))
                lg_req.append(NoEscape(r'\beta_{lg} &= \frac{8d}{3d + l_g}\\'))
                lg_req.append(NoEscape(r'&= \frac{8 \times ' + str(d) + r'}{3 \times ' + str(d) + r' + ' + str(l_g) + r'}\\'))
                lg_req.append(NoEscape(r'&= ' + f'{(8 * d) / (3 * d + l_g):.3f}' + r'\\'))
                lg_req.append(NoEscape(r'\beta_{lg} &\leq \beta_{lj}\\'))
                lg_req.append(NoEscape(r'\beta_{lg} &= ' + f'{beta_lg:.2f}' + r'\\'))
                lg_status = ""
            else:
                beta_lg = 1.0
                lg_req.append(NoEscape(r'\text{Since } l_g &\leq 5d\\'))
                lg_req.append(NoEscape(r'l_g &= ' + str(l_g) + r' \text{ mm}, \quad 5d = ' + str(5 * d) + r' \text{ mm}\\'))
                lg_req.append(NoEscape(r'\beta_{lg} &= 1.0 \text{ (No reduction)}\\'))
                lg_status = "PASS"
            
            lg_req.append(NoEscape(r'&[\text{Ref. Cl. 10.3.3.2}]'))
            lg_req.append(NoEscape(r'\end{aligned}'))
            
            lg_prov = Math(inline=True)
            lg_prov.append(NoEscape(r'\beta_{lg} = ' + f'{beta_lg:.2f}'))
            
            self.report_check.append(["Large Grip Factor", lg_req, lg_prov, ''])

            if self.bolt.bolt_hole_type != "Standard":
                hole_req = Math(inline=True)
                hole_req.append(NoEscape(r'\begin{aligned}'))
                hole_req.append(NoEscape(r'\text{Hole Type: }' + self.bolt.bolt_hole_type + r'\\'))
                if "oversized" in self.bolt.bolt_hole_type.lower() or "short" in self.bolt.bolt_hole_type.lower():
                    hole_factor = 0.7
                else:  # long-slotted
                    hole_factor = 0.5
                hole_req.append(NoEscape(r'\text{Reduction Factor} &= ' + str(hole_factor) + r'\\'))
                hole_req.append(NoEscape(r'&[\text{Ref. Cl. 10.3.4}]'))
                hole_req.append(NoEscape(r'\end{aligned}'))
                self.report_check.append(["Hole Type Reduction", hole_req, "", ""])

            #=====================================
            # Section 2.3: Detailing Requirements
            #=====================================
            self.report_check.append([
                "SubSection", "Detailing Requirements", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])

            # 2.3.1 Minimum Spacing (Cl. 10.2.2)
            p_min = as_int(2.5 * bolt_dia_prov, 0)
            g_min = as_int(2.5 * bolt_dia_prov, 0)
            
            spacing_req = Math(inline=True)
            spacing_req.append(NoEscape(r'\begin{aligned}'))
            spacing_req.append(NoEscape(r'p_{\text{min}} &= 2.5 \cdot d\\'))
            spacing_req.append(NoEscape(r'&= 2.5 \times ' + str(bolt_dia_prov) + r'\\'))
            spacing_req.append(NoEscape(r'&= ' + str(p_min) + r' \text{ mm}\\'))
            spacing_req.append(NoEscape(r'g_{\text{min}} &= 2.5 \cdot d\\'))
            spacing_req.append(NoEscape(r'&= 2.5 \times ' + str(bolt_dia_prov) + r'\\'))
            spacing_req.append(NoEscape(r'&= ' + str(g_min) + r' \text{ mm}\\ \\'))
            spacing_req.append(NoEscape(r'&[\text{Ref. Cl. 10.2.2}]'))
            spacing_req.append(NoEscape(r'\end{aligned}'))
            
            spacing_prov = Math(inline=True)
            spacing_prov.append(NoEscape(r'\begin{aligned}'))
            spacing_prov.append(NoEscape(r'p_{\text{prov}} &= ' + str(pitch) + r' \text{ mm}\\'))
            if self.rows > 1:
                spacing_prov.append(NoEscape(r'g_{\text{prov}} &= ' + str(gauge) + r' \text{ mm}'))
            else:
                spacing_prov.append(NoEscape(r'g_{\text{prov}} &= \text{N/A}'))
            spacing_prov.append(NoEscape(r'\end{aligned}'))
            
            if self.rows > 1:
                spacing_status = "PASS" if (pitch >= p_min and gauge >= g_min) else "FAIL"
            else:
                spacing_status = "PASS" if (pitch >= p_min) else "FAIL"
                
            self.report_check.append(["Minimum Spacing", spacing_req, spacing_prov, spacing_status])

            # 2.3.2 Maximum Spacing (Cl. 10.2.3.1)
            plate_thk_min = min(plate1_thk_raw, plate2_thk_raw)
            p_max = as_int(min(32 * plate_thk_min, 300), 0)
            g_max = as_int(min(32 * plate_thk_min, 300), 0)
            
            max_spacing_req = Math(inline=True)
            max_spacing_req.append(NoEscape(r'\begin{aligned}'))
            max_spacing_req.append(NoEscape(r'p_{\text{max}} &= \min(32 \cdot t, 300 \text{ mm})\\'))
            max_spacing_req.append(NoEscape(r'&= \min(32 \times ' + str(plate_thk_min) + r', 300)\\'))
            max_spacing_req.append(NoEscape(r'&= ' + str(p_max) + r' \text{ mm}\\'))
            max_spacing_req.append(NoEscape(r'g_{\text{max}} &= \min(32 \cdot t, 300 \text{ mm})\\'))
            max_spacing_req.append(NoEscape(r'&= \min(32 \times ' + str(plate_thk_min) + r', 300)\\'))
            max_spacing_req.append(NoEscape(r'&= ' + str(g_max) + r' \text{ mm}\\ \\'))
            max_spacing_req.append(NoEscape(r'&[\text{Ref. Cl. 10.2.3.1}]'))
            max_spacing_req.append(NoEscape(r'\end{aligned}'))
            
            max_spacing_prov = Math(inline=True)
            max_spacing_prov.append(NoEscape(r'\begin{aligned}'))
            max_spacing_prov.append(NoEscape(r'p_{\text{prov}} &= ' + str(pitch) + r' \text{ mm}\\'))
            if self.rows > 1:
                max_spacing_prov.append(NoEscape(r'g_{\text{prov}} &= ' + str(gauge) + r' \text{ mm}'))
            else:
                max_spacing_prov.append(NoEscape(r'g_{\text{prov}} &= \text{N/A}'))
            max_spacing_prov.append(NoEscape(r'\end{aligned}'))
            
            if self.rows > 1:
                max_spacing_status = "PASS" if (pitch <= p_max and gauge <= g_max) else "FAIL"
            else:
                max_spacing_status = "PASS" if (pitch <= p_max) else "FAIL"
                
            self.report_check.append(["Maximum Spacing", max_spacing_req, max_spacing_prov, max_spacing_status])

            # 2.3.3 Edge Distance (Cl. 10.2.4)
            bolt_hole_type_str = str(self.bolt.bolt_hole_type) if hasattr(self.bolt, 'bolt_hole_type') else "Standard"
            d_hole = IS800_2007.cl_10_2_1_bolt_hole_size(d, bolt_hole_type_str)
            
            if "Sheared" in edge_type or "hand flame cut" in edge_type:
                e_min_calc = f2(1.7 * d_hole, 0.0)
                e_min_multiplier = 1.7
            else:  # Rolled, machine-flame cut, sawn and planed
                e_min_calc = f2(1.5 * d_hole, 0.0)
                e_min_multiplier = 1.5
            
            epsilon = math.sqrt(250 / fy)
            e_max_calc = f2(12 * plate_thk_min * epsilon, 0.0)
            
            edge_req = Math(inline=True)
            edge_req.append(NoEscape(r'\begin{aligned}'))
            edge_req.append(NoEscape(r'e_{\min} &= ' + str(e_min_multiplier) + r' \cdot d_0\\'))
            edge_req.append(NoEscape(r'&= ' + str(e_min_multiplier) + r' \times ' + f'{d_hole:.1f}' + r' = ' + f'{e_min_calc:.1f}' + r' \text{ mm}\\'))
            edge_req.append(NoEscape(r'e_{\text{max}} &= 12 \cdot t \cdot \varepsilon\\'))
            edge_req.append(NoEscape(r'&= 12 \times ' + str(plate_thk_min) + r' \times ' + f'{epsilon:.2f}' + r'\\'))
            edge_req.append(NoEscape(r'&= ' + str(e_max_calc) + r' \text{ mm}\\ \\'))
            edge_req.append(NoEscape(r'&[\text{Ref. Cl. 10.2.4}]'))
            edge_req.append(NoEscape(r'\end{aligned}'))
            
            edge_prov = Math(inline=True)
            edge_prov.append(NoEscape(r'e_{\text{prov}} = ' + str(e_dist) + r' \text{ mm}'))
            
            edge_status = "PASS" if (e_dist >= e_min_calc and e_dist <= e_max_calc) else "FAIL"
            self.report_check.append(["Edge Distance", edge_req, edge_prov, edge_status])

            #===============================
            # Section 2.4: Number of Bolts
            #===============================
            self.report_check.append([
                "SubSection", "Number of Bolts Required", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])

            bolts_req_initial = math.ceil(axial_kN / bolt_final_cap) if bolt_final_cap > 0 else 0
            
            bolts_eq = Math(inline=True)
            bolts_eq.append(NoEscape(r'\begin{aligned}\\'))
            bolts_eq.append(NoEscape(r'n &= \frac{P}{V_{db}}\\\\'))
            bolts_eq.append(NoEscape(r'&= \frac{' + str(axial_kN) + r'}{' + str(bolt_final_cap) + r'}\\\\'))
            bolts_eq.append(NoEscape(r'&= ' + str(bolts_req_initial) + r' \text{ no.}\\'))
            bolts_eq.append(NoEscape(r'\end{aligned}'))
            
            self.report_check.append(["Bolts Required", f" {axial_kN:.2f} kN", bolts_eq, ""])

            #===============================
            # Section 2.5: Bolt Arrangement
            #===============================
            self.report_check.append([
                "SubSection", "Bolt Arrangement", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])
            
            self.report_check.append([
                "Bolt Pattern", f"{n_bolts}", f"Arrangement: {rows} rows × {cols} columns", ""
            ])

            # 2.5.2 Connection Length
            # Reference: Symmetrical layout rules. N. Subramanian, Design of Steel Structures, Sec. 3.8 / Fig 3.20.
            conn_len_req = Math(inline=True)
            conn_len_req.append(NoEscape(r'\begin{aligned}'))
            if cols > 1:
                conn_len_req.append(NoEscape(r'L_{conn} &= (n_c - 1) \cdot p + 2 \cdot e_{end}\\'))
                conn_len_req.append(NoEscape(r'&= (' + str(cols) + r' - 1) \times ' + str(pitch) + r' + 2 \times ' + str(end_d) + r'\\'))
            else:
                conn_len_req.append(NoEscape(r'L_{conn} &= 2 \cdot e_{end}\\'))
                conn_len_req.append(NoEscape(r'&= 2 \times ' + str(end_d) + r'\\'))
            conn_len_req.append(NoEscape(r'&= ' + f'{self.len_conn:.1f}' + r' \text{ mm}\\'))
            conn_len_req.append(NoEscape(r'&\text{(extreme-bolt distance along load} + 2 e_{end};\\'))
            conn_len_req.append(NoEscape(r'&\ \text{distinct from } l_j \text{ used for long-joint reduction)}\\'))
            conn_len_req.append(NoEscape(r'&[\text{Ref. N. Subramanian, Sec. 3.8}]'))
            conn_len_req.append(NoEscape(r'\end{aligned}'))
            
            conn_len_prov = Math(inline=True)
            conn_len_prov.append(NoEscape(r'L_{conn, prov} = ' + f'{self.len_conn:.1f}' + r' \text{ mm}'))
            
            self.report_check.append(["Connection Length", conn_len_req, conn_len_prov, "PASS"])

            #================================
            # Section 2.6: Base Metal Strength
            #================================
            self.report_check.append([
                "SubSection", "Base Metal Strength", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])

            # IS 800:2007 Cl. 6.2: gross section area = width × t_min
            area_calc = Math(inline=True)
            area_calc.append(NoEscape(r'\begin{aligned}'))
            area_calc.append(NoEscape(r'A_g &= b \times t_{\min}\\'))
            area_calc.append(NoEscape(
                r'&= ' + str(width) + r' \times ' + str(plate_thk_min)
                + r' = ' + str(A_g) + r' \text{ mm}^2'))
            if not is_comp:
                # IS 800:2007 Cl. 6.3: net area deducts bolt holes from gross width
                area_calc.append(NoEscape(r'\\A_n &= (b - n_h \cdot d_0) \times t_{\min}\\'))
                area_calc.append(NoEscape(
                    r'&= (' + str(width) + r' - ' + str(n_holes_disp)
                    + r' \times ' + str(d_hole_disp) + r') \times '
                    + str(plate_thk_min) + r' = ' + str(A_n) + r' \text{ mm}^2'))
            area_calc.append(NoEscape(r'\end{aligned}'))
            self.report_check.append(["Gross / Net Area", "", area_calc, ""])

            if is_comp:
                base_req = Math(inline=True)
                base_req.append(NoEscape(r'\begin{aligned}\\'))
                base_req.append(NoEscape(r'P_d &= \frac{A_g \cdot f_y}{\gamma_{m0}}\\\\'))
                base_req.append(NoEscape(r'&= \frac{' + str(A_g) + r' \times ' + str(fy) + r'}{1.10}\\\\'))
                base_req.append(NoEscape(r'&= ' + f'{base_metal_capacity_kN:.2f}' + r' \text{ kN}\\'))
                base_req.append(NoEscape(r'&[\text{Ref. Cl. 7.1.2}]'))
                base_req.append(NoEscape(r'\end{aligned}'))
                
                base_status = "PASS" if base_metal_capacity_kN >= axial_kN else "FAIL"
                self.report_check.append(["Plate Tension Capacity", "", base_req, base_status])
            else:
                # 1. Gross Section Yielding
                yield_req = Math(inline=True)
                yield_req.append(NoEscape(r'\begin{aligned}\\'))
                yield_req.append(NoEscape(r'T_{dg} &= \frac{A_g \cdot f_y}{\gamma_{m0} \times 1000}\\\\'))
                yield_req.append(NoEscape(r'&= \frac{' + str(A_g) + r' \times ' + str(fy) + r'}{1.10 \times 1000}\\\\'))
                yield_req.append(NoEscape(r'&= ' + f'{T_dg:.2f}' + r' \text{ kN}\\'))
                yield_req.append(NoEscape(r'&[\text{Ref. Cl. 6.2}]'))
                yield_req.append(NoEscape(r'\end{aligned}'))
                self.report_check.append(["Gross Section Yield", "", yield_req, ""])

                # 2. Net Section Rupture
                # Plates: full cross-section connected via cover plates → no shear lag (IS 800:2007 Cl. 6.3)
                rup_req = Math(inline=True)
                rup_req.append(NoEscape(r'\begin{aligned}\\'))
                rup_req.append(NoEscape(r'T_{dn} &= \frac{0.9 \cdot A_n \cdot f_u}{\gamma_{m1} \times 1000}\\'))
                rup_req.append(NoEscape(
                    r'&= \frac{0.9 \times '
                    + str(A_n) + r' \times ' + str(fu) + r'}{1.25 \times 1000}\\'))
                rup_req.append(NoEscape(r'&= ' + f'{T_dn:.2f}' + r' \text{ kN}\\'))
                rup_req.append(NoEscape(r'&[\text{Ref. Cl. 6.3}]'))
                rup_req.append(NoEscape(r'\end{aligned}'))
                self.report_check.append(["Net Section Rupture", "", rup_req, ""])

                # 3. Block Shear (Cl 6.4)
                # Recalculate areas for report clarity
                # Note: We use the same logic as the solver's check_base_metal_strength
                n_r = self.rows
                p = self.final_pitch
                g_val = self.final_gauge
                e_val = self.final_end_dist
                dia_hole = IS800_2007.cl_10_2_1_bolt_hole_size(d, str(self.bolt.bolt_hole_type))
                
                t_min = min(plate1_thk_raw, plate2_thk_raw)
                
                Avg = t_min * ((n_r - 1) * g_val + e_val)
                Avn = t_min * ((n_r - 1) * g_val + e_val - (n_r - 0.5) * dia_hole)
                Atg = t_min * e_val
                Atn = t_min * (e_val - 0.5 * dia_hole)
                
                Tdb1 = (Avg * fy / (math.sqrt(3) * 1.10) + 0.9 * Atn * fu / 1.25) / 1000
                Tdb2 = (0.9 * Avn * fu / (math.sqrt(3) * 1.25) + Atg * fy / 1.10) / 1000
                Tdb = min(Tdb1, Tdb2)

                block_req = Math(inline=True)
                block_req.append(NoEscape(r'\begin{aligned}'))
                block_req.append(NoEscape(r'T_{db1} &= \left( \frac{A_{vg} f_y}{\sqrt{3} \gamma_{m0}} + \frac{0.9 A_{tn} f_u}{\gamma_{m1}} \right)\\'))
                block_req.append(NoEscape(r'&= \left( \frac{' + f'{Avg:.0f}' + r' \times ' + str(fy) + r'}{\sqrt{3} \times 1.10} + \frac{0.9 \times ' + f'{Atn:.0f}' + r' \times ' + str(fu) + r'}{1.25} \right)\\'))
                block_req.append(NoEscape(r'&= ' + f'{Tdb1:.2f}' + r' \text{ kN}\\\\'))
                block_req.append(NoEscape(r'T_{db2} &= \left( \frac{0.9 A_{vn} f_u}{\sqrt{3} \gamma_{m1}} + \frac{A_{tg} f_y}{\gamma_{m0}} \right)\\'))
                block_req.append(NoEscape(r'&= \left( \frac{0.9 \times ' + f'{Avn:.0f}' + r' \times ' + str(fu) + r'}{\sqrt{3} \times 1.25} + \frac{' + f'{Atg:.0f}' + r' \times ' + str(fy) + r'}{1.10} \right)\\'))
                block_req.append(NoEscape(r'&= ' + f'{Tdb2:.2f}' + r' \text{ kN}\\\\'))
                block_req.append(NoEscape(r'T_{db} &= \min(T_{db1}, T_{db2}) = ' + f'{Tdb:.2f}' + r' \text{ kN}\\'))
                block_req.append(NoEscape(r'&[\text{Ref. Cl. 6.4.1}]'))
                block_req.append(NoEscape(r'\end{aligned}'))
                self.report_check.append(["Block Shear", "", block_req, ""])

                # Governing Strength
                base_req = Math(inline=True)
                base_req.append(NoEscape(r'\begin{aligned}'))
                base_req.append(NoEscape(r'T_d &= \min(T_{dg}, T_{dn}, T_{db})\\'))
                base_req.append(NoEscape(r'&= ' + f'{base_metal_capacity_kN:.2f}' + r' \text{ kN}\\'))
                base_req.append(NoEscape(r'\end{aligned}'))
                
                base_status = "PASS" if base_metal_capacity_kN >= axial_kN else "FAIL"
                self.report_check.append(["Plate Tension Capacity", "", base_req, base_status])

            #=============================
            # Section 2.7: Design Summary
            #=============================
            self.report_check.append([
                "SubSection", "Design Summary", "|p{4cm}|p{5cm}|p{5.5cm}|p{1.5cm}|"
            ])

            bolt_capacity_total = f2(bolt_final_cap * n_bolts, 0.0)
            bolt_ur = axial_kN / bolt_capacity_total if bolt_capacity_total > 0 else 999.0

            plate_ur = axial_kN / base_metal_capacity_kN if base_metal_capacity_kN > 0 else 999.0

            # Overall UR is max of both
            overall_ur_val = max(bolt_ur, plate_ur)
            overall_ur = round(overall_ur_val, 3)

            # Total bolt-group capacity, shown with intermediate substitution.
            # V_db already embeds the long-joint (beta_lj) and large-grip (beta_lg) reductions.
            grp_req = Math(inline=True)
            grp_req.append(NoEscape(r'\begin{aligned}\\'))
            grp_req.append(NoEscape(r'V_{group} &= n \cdot V_{db}\\'))
            grp_req.append(NoEscape(r'&\text{(}V_{db}\text{ already includes }\beta_{lj},\beta_{lg}\text{)}\\'))
            grp_req.append(NoEscape(r'&= ' + str(n_bolts) + r' \times ' + str(bolt_final_cap) + r'\\'))
            grp_req.append(NoEscape(r'&= ' + str(bolt_capacity_total) + r' \text{ kN}'))
            grp_req.append(NoEscape(r'\end{aligned}'))
            self.report_check.append(["Total Bolt Group Capacity", "", grp_req, ""])

            # Explicit governing component (which check controls the design).
            governing = "Bolt" if bolt_ur >= plate_ur else "Plate"
            self.report_check.append([
                "Governing Component", "",
                f"{governing} (UR_bolt = {bolt_ur:.3f}, UR_plate = {plate_ur:.3f})",
                ""
            ])

            ur_req = Math(inline=True)
            ur_req.append(NoEscape(r'\begin{aligned}\\'))
            ur_req.append(NoEscape(r'\text{Bolt Capacity} &= ' + str(bolt_capacity_total) + r' \text{ kN}\\'))
            ur_req.append(NoEscape(r'\text{Plate Capacity} &= ' + str(base_metal_capacity_kN) + r' \text{ kN}\\\\'))
            ur_req.append(NoEscape(r'\text{UR}_{\text{bolt}} &= \frac{' + str(axial_kN) + r'}{' + str(bolt_capacity_total) + r'}\\'))
            ur_req.append(NoEscape(r'&= ' + f'{bolt_ur:.3f}' + r'\\\\'))
            ur_req.append(NoEscape(r'\text{UR}_{\text{plate}} &= \frac{' + str(axial_kN) + r'}{' + str(base_metal_capacity_kN) + r'}\\'))
            ur_req.append(NoEscape(r'&= ' + f'{plate_ur:.3f}' + r'\\\\'))
            ur_req.append(NoEscape(r'\text{UR}_{\text{final}} &= \max(\text{UR}_{\text{bolt}}, \text{UR}_{\text{plate}})\\'))
            ur_req.append(NoEscape(r'&= ' + str(overall_ur) + r'\end{aligned}'))
            
            util_status = "PASS" if overall_ur_val <= 1.0 else "FAIL"
            self.report_check.append(["Utilization Ratio", f"{axial_kN:.2f} kN", ur_req, util_status])

            Disp_2d_image = []
            Disp_3D_image = "/ResourceFiles/images/3d.png"
            rel_path = os.path.abspath(".").replace("\\", "/")
            fname_no_ext = popup_summary.get("filename", "ButtJointBoltedReport")
            folder = popup_summary.get('folder', './reports')
            os.makedirs(folder, exist_ok=True)

            report_ok = CreateLatex.save_latex(
                CreateLatex(), self.report_input, self.report_check,
                popup_summary, fname_no_ext, rel_path, Disp_2d_image, Disp_3D_image,
                module=self.module
            )
            if report_ok:
                self.logger.info(f"Report generated successfully: {fname_no_ext}.pdf")
            else:
                self.logger.error(f"Report generation failed: {fname_no_ext}.pdf was not produced")
            return report_ok

        except Exception as e:
            print(f"WARNING in save_design(): {e}")
            import traceback
            traceback.print_exc()
            return False
