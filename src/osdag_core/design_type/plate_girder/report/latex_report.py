"""
Module: latex_report.py
Description: DDCL-COMPLIANT Design Report Generator for Plate Girder (Updated)
Author: Roushan Raj
Date: 2026-01-16
"""

import logging
from pylatex import Math
from pylatex.utils import NoEscape
from ....design_report.reportGenerator_latex import CreateLatex
from ....Common import KEY_DISP_SEC_PROFILE
from ....utils.common.Unsymmetrical_Section_Properties import Unsymmetrical_I_Section_Properties
import os
import math
from ..checks.shear import tension_field_unequal_I_corrected, calc_K_v
from ....utils.common.is800_2007 import IS800_2007
from ..core.section import shear_stress_unsym_I

def save_design(popup_summary):
    """Generate LaTeX design report for Plate Girder module"""
    unique_logger_name = 'Osdag_plate_girder_flexure'
    logger = logging.getLogger(unique_logger_name)
    logger.info(" :=========Start of design report generation===========")

    try:
        pg_obj = popup_summary.get('plate_girder_object')
        if pg_obj is None:
            logger.error("Plate Girder Object is None")
            return False
            
        if not pg_obj.design_status:
            logger.warning("Design is not complete/failed checks. Generating report with failures.")

        report_input = prepare_report_input(pg_obj, logger)
        report_check = prepare_design_checks(pg_obj, logger)

        # Prepare report summary
        report_summary = popup_summary.copy()
        if 'ProfileSummary' not in report_summary:
            report_summary['ProfileSummary'] = {
                'CompanyName': report_summary.get('CompanyName', ''),
                'CompanyLogo': report_summary.get('CompanyLogo', ''),
                'Group/TeamName': report_summary.get('Group/TeamName', ''),
                'Designer': report_summary.get('Designer', '')
            }
        
        report_summary.setdefault('ProjectTitle', 'Plate Girder Design')
        report_summary.setdefault('Subtitle', 'Welded Plate Girder')
        report_summary.setdefault('JobNumber', '')
        report_summary.setdefault('Client', '')
        report_summary['does_design_exist'] = pg_obj.design_status
        report_summary.setdefault('logger_messages', '')
        
        # Image paths
        Disp_2d_image = []
        Disp_3D_image = "/ResourceFiles/images/3d.png"
        rel_path = os.path.abspath(".").replace("\\", "/")
        fname_no_ext = popup_summary.get("filename", "ButtJointWeldedReport")
        folder = popup_summary.get('folder', './reports')
        os.makedirs(folder, exist_ok=True)
                
        report_ok = CreateLatex.save_latex(
            CreateLatex(), report_input, report_check,
            popup_summary, fname_no_ext, rel_path, Disp_2d_image, Disp_3D_image,
            module="Plate Girder"
        )
        if not report_ok:
            logger.error(f"Report generation failed: {fname_no_ext}.pdf was not produced")
            return False
        logger.info(f"Report generated successfully: {fname_no_ext}.pdf")

        pdf_file_path = os.path.join(folder, f"{fname_no_ext}.pdf")
        if os.path.exists(pdf_file_path):
            file_size = os.path.getsize(pdf_file_path)
            print(f"SUCCESS: Report generated: {pdf_file_path} ({file_size} bytes)")
            return True
        else:
            print("ERROR: PDF not found")
            return False

    except Exception as e:
        logger.error(f"Report generation failed: {str(e)}")
        return False


def prepare_report_input(pg_obj, logger):
    """
    Prepare input section - ONLY user inputs, NO calculations
    """
    report_input = {}

    try:
        report_input['Module'] = 'PLATE GIRDER'
        report_input['Main Module'] = 'Flexural Member'
        # ==================== 1. General Inputs ====================
        report_input['General Inputs'] = 'TITLE'
        
        # Material
        material = getattr(pg_obj, 'material', None)
        report_input['Material Grade'] = getattr(material, 'material', 'E 250') if material else 'E 250'
        
        # Structure Type
        # Try to get from attributes, fallback to reasonable default if missing
        report_input['Type of Structure'] = getattr(pg_obj, 'structure_type', 'Industrial Structure')
        
        # Normalize design load type (e.g., "Live load" -> "Live Load")
        design_load = getattr(pg_obj, 'design_load_type', 'Dead load')
        if design_load.lower() == 'live load':
            design_load = 'Live Load'
        elif design_load.lower() == 'dead load':
            design_load = 'Dead Load'
        report_input['Design Load'] = design_load
        
        report_input['Member Options'] = getattr(pg_obj, 'member_option', 'Simple span')
        
        # Replace 'NA' with 'Not Applicable' for supporting options
        supp_opt = getattr(pg_obj, 'supporting_option', 'Not Applicable')
        if supp_opt.upper() == 'NA':
            supp_opt = 'Not Applicable'
        report_input['Supporting Options'] = supp_opt

        
        # Torsional Restraint
        report_input['Torsional Restraint'] = getattr(pg_obj, 'torsional_res', 'Fully Restrained')
        
        # Warping Restraint
        report_input['Warping Restraint'] = getattr(pg_obj, 'warping', 'No Restraint')
        
        # Span
        report_input['Span (mm)'] = round(getattr(pg_obj, 'length', 0), 1)
        
        if hasattr(pg_obj, 'max_deflection'):
             report_input['Maximum deflection observed (mm)'] = getattr(pg_obj, 'max_deflection', '-')

        # ==================== Girder Properties ====================
        girder_props = {}
        girder_props[KEY_DISP_SEC_PROFILE] = 'ISection'

        # Material Properties
        if material:
            girder_props['Material'] = getattr(material, 'material', 'E 250')
            girder_props['Ultimate Strength (MPa)'] = getattr(material, 'fu', 410)
            girder_props['Yield Strength (MPa)'] = getattr(material, 'fy', 250)
            E = getattr(material, 'modulus_of_elasticity', 200000)
            girder_props['Modulus of Elasticity (MPa)'] = E
            mu = getattr(material, 'poisson_ratio', 0.3)
            girder_props["Poisson's Ratio"] = mu
            # Calculate G if not present
            if hasattr(material, 'shear_modulus'):
                 girder_props['Modulus of Rigidity (MPa)'] = getattr(material, 'shear_modulus')
            else:
                 girder_props['Modulus of Rigidity (MPa)'] = round(E / (2 * (1 + mu)), 2)
            
            girder_props['Thermal Expansion'] = getattr(material, 'coeff_thermal_expansion', 12e-6)

        girder_props['Type'] = 'Welded'

        # Geometry for Calculation
        D = getattr(pg_obj, 'total_depth', 0)
        bf_top = getattr(pg_obj, 'top_flange_width', 0)
        bf_bot = getattr(pg_obj, 'bottom_flange_width', 0)
        tw = getattr(pg_obj, 'web_thickness', 0)
        tf_top = getattr(pg_obj, 'top_flange_thickness', 0)
        tf_bot = getattr(pg_obj, 'bottom_flange_thickness', 0)

        # Section Properties Calculations
        girder_props['Mass (kg/m)'] = Unsymmetrical_I_Section_Properties.calc_mass(D, bf_top, bf_bot, tw, tf_top, tf_bot)
        girder_props['Area (cm$^2$)' ] = round(Unsymmetrical_I_Section_Properties.calc_area(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 100, 2)
        
        girder_props['Moment of Area, $I_z$ (cm$^4$)' ] = round(Unsymmetrical_I_Section_Properties.calc_MomentOfAreaZ(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 10000, 2)
        girder_props['Moment of Area, $I_y$ (cm$^4$)' ] = round(Unsymmetrical_I_Section_Properties.calc_MomentOfAreaY(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 10000, 2)
        
        girder_props['Radius of Gyration, $r_z$ (cm)'] = round(Unsymmetrical_I_Section_Properties.calc_RadiusOfGyrationZ(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 10, 2)
        girder_props['Radius of Gyration, $r_y$ (cm)'] = round(Unsymmetrical_I_Section_Properties.calc_RadiusOfGyrationY(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 10, 2)
        
        girder_props['Elastic Modulus, $Z_{ez}$ (cm$^3$)' ] = round(Unsymmetrical_I_Section_Properties.calc_ElasticModulusZz(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 1000, 2)
        girder_props['Elastic Modulus, $Z_{ey}$ (cm$^3$)' ] = round(Unsymmetrical_I_Section_Properties.calc_ElasticModulusZy(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 1000, 2)
        
        girder_props['Plastic Modulus, $Z_{pz}$ (cm$^3$)' ] = round(Unsymmetrical_I_Section_Properties.calc_PlasticModulusZ(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 1000, 2)
        girder_props['Plastic Modulus, $Z_{py}$ (cm$^3$)' ] = round(Unsymmetrical_I_Section_Properties.calc_PlasticModulusY(D, bf_top, bf_bot, tw, tf_top, tf_bot) / 1000, 2)

        report_input['Girder Properties'] = girder_props
        
        # ==================== 2. Dimensions Inputs ====================
        report_input['Dimensions Inputs'] = 'TITLE'
        
        report_input['Top Flange Width (mm)'] = round(getattr(pg_obj, 'top_flange_width', 0), 1)
        report_input['Top Flange Thickness (mm)'] = round(getattr(pg_obj, 'top_flange_thickness', 0), 1)
        report_input['Bottom Flange Width (mm)'] = round(getattr(pg_obj, 'bottom_flange_width', 0), 1)
        report_input['Bottom Flange Thickness (mm)'] = round(getattr(pg_obj, 'bottom_flange_thickness', 0), 1)
        report_input['Depth of Section (mm)'] = round(getattr(pg_obj, 'total_depth', 0), 1)
        report_input['Web Thickness (mm)'] = round(getattr(pg_obj, 'web_thickness', 0), 1)

        # ==================== 3. Load Inputs ====================
        report_input['Load Inputs'] = 'TITLE'
        
        load = getattr(pg_obj, 'load', None)
        if load:
            report_input['Maximum Bending Moment (kN-m)'] = round(getattr(load, 'moment', 0) * 1e-6, 2)
            report_input['Maximum Shear Force (kN)'] = round(getattr(load, 'shear_force', 0) * 1e-3, 2)
        else:
            report_input['Maximum Bending Moment (kN-m)'] = 0
            report_input['Maximum Shear Force (kN)'] = 0
            
        report_input['Bending moment diagram shape'] = getattr(pg_obj, 'moment_diagram_type', 'Uniform Loading')

        # ==================== 4. Support Condition Inputs ====================
        report_input['Support Condition Inputs'] = 'TITLE'
        
        report_input['Support Condition'] = getattr(pg_obj, 'support_type', 'Major Laterally Supported')
        report_input['Bearing length (mm)'] = round(getattr(pg_obj, 'b1', 0), 1)

        # ==================== 5. Web Philosophy Inputs ====================
        report_input['Web Philosophy Inputs'] = 'TITLE'
        
        report_input['Web Type'] = getattr(pg_obj, 'web_philosophy', 'Thick Web without ITS')

        # Additional Material Details (Standard)
        if material:
            report_input['Yield Strength, fy (MPa)'] = round(getattr(material, 'fy', 0), 1)
            report_input['Ultimate Strength, fu (MPa)'] = round(getattr(material, 'fu', 0), 1)

    except Exception as e:
        logger.error(f"Error preparing report input: {str(e)}")

    return report_input

def prepare_design_checks(pg_obj, logger):
    """
    Prepare design checks - DDCL compliant with multi-line equations
    All equations formatted per lap_joint_bolted.py pattern
    """
    report_check = []
    table_format = '|p{4cm}|p{4.5cm}|p{6cm}|p{1.5cm}|'

    try:
        # ==================== GET VALUES FROM PG_OBJ ====================
        # Material
        material = getattr(pg_obj, 'material', None)
        fy = round(material.fy, 1) if material else 250
        fu = round(material.fu, 1) if material else 410
        E = getattr(material, 'modulus_of_elasticity', 200000) if material else 200000

        # Loads
        load = getattr(pg_obj, 'load', None)
        M_applied = round(getattr(load, 'moment', 0) * 1e-6, 2) if load else 0
        V_applied = round(getattr(load, 'shear_force', 0) * 1e-3, 2) if load else 0

        # Dimensions
        D = getattr(pg_obj, 'total_depth', 0)
        d = getattr(pg_obj, 'eff_depth', 0)
        tw = getattr(pg_obj, 'web_thickness', 0)
        tf_top = getattr(pg_obj, 'top_flange_thickness', 0)
        tf_bot = getattr(pg_obj, 'bottom_flange_thickness', 0)
        bf_top = getattr(pg_obj, 'top_flange_width', 0)
        bf_bot = getattr(pg_obj, 'bottom_flange_width', 0)
        L = getattr(pg_obj, 'length', 0)

        # Design parameters
        gamma_m0 = getattr(pg_obj, 'gamma_m0', 1.1)
        epsilon = getattr(pg_obj, 'epsilon', 1.0)

        # Design decisions from pg_obj
        section_class = getattr(pg_obj, 'section_class', None)
        if section_class is None:
            section_class = getattr(pg_obj, 'section_classification_val', 'NA')

        design_status = getattr(pg_obj, 'design_status', False)
        shear_flag1 = getattr(pg_obj, 'shearflag1', False)
        shear_flag2 = getattr(pg_obj, 'shearflag2', False)
        shear_flag3 = getattr(pg_obj, 'shearflag3', False)
        moment_checks = getattr(pg_obj, 'momentchecks', False)
        defl_check = getattr(pg_obj, 'defl_check', False)
        web_philosophy = getattr(pg_obj, 'web_philosophy', '')
        # Intermediate stiffener spacing is referenced by several later subsections
        # (Longitudinal Stiffener, Stiffener Design Summary). Extract it up front with a
        # safe default so those subsections never fail with NameError when the
        # Intermediate Stiffener subsection is skipped for a given design case.
        c = getattr(pg_obj, 'c', 0)
        # pg_obj.c may be a non-numeric marker (e.g. 'NA') when no intermediate stiffener
        # spacing applies; coerce to a float so the subsections that use it in arithmetic
        # (Intermediate/Longitudinal Stiffener) never fail with a type error.
        try:
            c = float(c)
        except (TypeError, ValueError):
            c = 0
        # Deflection limit ratio is computed in the Deflection subsection but also read
        # in the Overall Design Check subsection. Initialise it up front so the latter
        # never fails with UnboundLocalError if the Deflection subsection is skipped.
        defl_limit_ratio = 600

        # ==================== SECTION CLASSIFICATION ====================
        report_check.append(['SubSection', 'Section Classification', table_format])

        # Top flange slenderness
        if bf_top > 0 and tf_top > 0:
            btf_top = round((bf_top - tw) / (2 * tf_top), 2)

            btf_eq = Math(inline=True)
            btf_eq.append(NoEscape(r'\begin{aligned}\\'))
            btf_eq.append(NoEscape(rf'\dfrac{{b_f - t_w}}{{2 t_f}} &= \dfrac{{{bf_top:.1f} - {tw:.1f}}}{{2 \times {tf_top:.1f}}}\\'))
            btf_eq.append(NoEscape(rf'&= {btf_top:.2f}\\'))
            btf_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Table 2]}\\'))
            btf_eq.append(NoEscape(r'\end{aligned}'))

            # Determine Class
            outstand_top = (bf_top - tw) / 2
            class_top = IS800_2007.Table2_i(outstand_top, tf_top, fy, 'Welded')[0]

            report_check.append([
                'Top Flange Slenderness Ratio',
                '',
                btf_eq,
                class_top
            ])

        # Bottom flange slenderness
        if bf_bot > 0 and tf_bot > 0:
            btf_bot = round((bf_bot - tw) / (2 * tf_bot), 2)

            btf_bot_eq = Math(inline=True)
            btf_bot_eq.append(NoEscape(r'\begin{aligned}\\'))
            btf_bot_eq.append(NoEscape(rf'\dfrac{{b_f - t_w}}{{2 t_f}} &= \dfrac{{{bf_bot:.1f} - {tw:.1f}}}{{2 \times {tf_bot:.1f}}}\\'))
            btf_bot_eq.append(NoEscape(rf'&= {btf_bot:.2f}\\'))
            btf_bot_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Table 2]}\\'))
            btf_bot_eq.append(NoEscape(r'\end{aligned}'))

            # Determine Class
            outstand_bot = (bf_bot - tw) / 2
            class_bot = IS800_2007.Table2_i(outstand_bot, tf_bot, fy, 'Welded')[0]

            report_check.append([
                'Bottom Flange Slenderness Ratio',
                '',
                btf_bot_eq,
                class_bot
            ])

        # Web slenderness
        d_tw_ratio = round(d / tw, 2) if tw > 0 else 0

        dtw_eq = Math(inline=True)
        dtw_eq.append(NoEscape(r'\begin{aligned}\\'))
        dtw_eq.append(NoEscape(rf'\dfrac{{d}}{{t_w}} &= \dfrac{{{d:.1f}}}{{{tw:.1f}}}\\'))
        dtw_eq.append(NoEscape(rf'&= {d_tw_ratio:.2f}\\'))
        dtw_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Table 2]}\\'))
        dtw_eq.append(NoEscape(r'\end{aligned}'))

        web_depth = d
        class_web = IS800_2007.Table2_iii(web_depth, tw, fy)

        report_check.append([
            'Web Slenderness Ratio',
            '',
            dtw_eq,
            class_web
        ])

        # Overall section classification
        overall_eq = Math(inline=True)
        overall_eq.append(NoEscape(r'\begin{aligned}\\'))
        overall_eq.append(NoEscape(r'&\text{Governing classification based on}\\'))
        overall_eq.append(NoEscape(r'&\text{most critical element}\\'))
        overall_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Table 2]}\\'))
        overall_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            'Overall Section Classification',
            overall_eq,
            str(section_class), 
            ''
        ])

        # ==================== SHEAR CAPACITY CHECK ====================
        report_check.append(['SubSection', 'Shear Capacity Check', table_format])

        V_d_N = getattr(pg_obj, 'V_d', 0)
        V_d = round(V_d_N / 1000, 2) if V_d_N else 0

        # Effective depth
        d_eq = Math(inline=True)
        d_eq.append(NoEscape(r'\begin{aligned}\\'))
        d_eq.append(NoEscape(r'd &= D - t_{f,top} - t_{f,bottom}\\\\'))
        d_eq.append(NoEscape(rf'&= {D:.1f} - {tf_top:.1f} - {tf_bot:.1f}\\\\'))
        d_eq.append(NoEscape(rf'&= {d:.1f} \text{{ mm}}\\'))
        d_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            NoEscape(r'Effective web depth ($d$)'),
            '',
            d_eq,
            ''
        ])

        # Shear area
        Avw = round(d * tw, 2)

        avw_eq = Math(inline=True)
        avw_eq.append(NoEscape(r'\begin{aligned}\\'))
        avw_eq.append(NoEscape(rf'A_{{vw}} &= d \times t_w\\'))
        avw_eq.append(NoEscape(rf'&= {d:.1f} \times {tw:.1f}\\'))
        avw_eq.append(NoEscape(rf'&= {Avw:.2f} \text{{ mm}}^2\\'))
        avw_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4]}\\'))
        avw_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            NoEscape(r'Shear Area'),
            '',
            avw_eq,
            ''
        ])

        # Design shear strength
        if web_philosophy == 'Thick Web without ITS':
            vd_eq = Math(inline=True)
            vd_eq.append(NoEscape(r'\begin{aligned}\\'))
            vd_eq.append(NoEscape(r'V_d &= \dfrac{A_{vw} \times f_y}{\sqrt{3} \times \gamma_{m0}}\\'))
            vd_eq.append(NoEscape(rf'&= \dfrac{{{Avw:.2f} \times {fy:.1f}}}{{\sqrt{{3}} \times {gamma_m0}}}\\'))
            vd_eq.append(NoEscape(rf'&= {V_d:.2f} \text{{ kN}}\\'))
            vd_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.1]}\\'))
            vd_eq.append(NoEscape(r'\end{aligned}'))

            shear_status = 'Pass' if shear_flag1 else 'Fail'

            report_check.append([
                NoEscape(r'Design Shear Strength'),
                f'{V_applied:.2f}',
                vd_eq, 
                shear_status
            ])
        else:
            # Thin web - Check if Tension Field or Simple Post Critical
            shear_method = getattr(pg_obj, 'x', 'Simple Post Critical')
            
            # Common parameters for both methods
            d_eff = getattr(pg_obj, 'eff_depth', 0)
            c_val = getattr(pg_obj, 'c', 0)
            if c_val == 'NA': c_val = 0 
            
            kv = calc_K_v(c_val, d_eff, web_philosophy)
            
            kv_nm = 5.35
            kv_m = 4.0
            a_ratio = c_val / d_eff if d_eff != 0 else 0
            
            kv_calc_eq = Math(inline=True)
            kv_calc_eq.append(NoEscape(r'\begin{aligned}\\'))
            kv_calc_eq.append(NoEscape(rf'\dfrac{{c}}{{d}} &= \dfrac{{{c_val:.1f}}}{{{d_eff:.1f}}} = {a_ratio:.2f}\\\\'))
            
            if a_ratio < 1.0:
                 kv_calc_eq.append(NoEscape(r'k_v &= 4.0 + \dfrac{5.35}{(c/d)^2}\\\\'))
                 kv_calc_eq.append(NoEscape(rf'&= 4.0 + \dfrac{{5.35}}{{({a_ratio:.2f})^2}} = {kv:.3f}\\'))
            else:
                 kv_calc_eq.append(NoEscape(r'k_v &= 5.35 + \dfrac{4.0}{(c/d)^2}\\\\'))
                 kv_calc_eq.append(NoEscape(rf'&= 5.35 + \dfrac{{4.0}}{{({a_ratio:.2f})^2}} = {kv:.3f}\\'))
            
            kv_calc_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2]}\\'))
            kv_calc_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                NoEscape(r'Buckling Coefficient'),
                '',
                kv_calc_eq,
                ''
            ])
            
            # Calculate Tau_crc, Lambda_w, Tau_b generically first using IS800 module logic 
            # (replicating shear.py logic for consistency)
            mu = 0.3
            tau_crc = IS800_2007.cl_8_4_2_2_tau_crc_Simple_postcritical(kv, E, mu, d_eff, tw)
            
            tau_cre_eq = Math(inline=True)
            tau_cre_eq.append(NoEscape(r'\begin{aligned}\\'))
            tau_cre_eq.append(NoEscape(r'\tau_{cr,e} &= \dfrac{k_v \pi^2 E}{12(1 - \mu^2)(d/t_w)^2}\\\\'))
            tau_cre_eq.append(NoEscape(rf'&= \dfrac{{{kv:.3f} \times \pi^2 \times {E}}}{{12(1 - 0.3^2)({d_eff:.1f}/{tw:.1f})^2}}\\\\'))
            tau_cre_eq.append(NoEscape(rf'&= {tau_crc:.2f} \text{{ MPa}}\\'))
            tau_cre_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2]}\\'))
            tau_cre_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                NoEscape(r'Elastic Critical Shear Stress'),
                '',
                tau_cre_eq,
                ''
            ])

            lambda_w = IS800_2007.cl_8_4_2_2_lambda_w_Simple_postcritical(fy, tau_crc)
            tau_b = IS800_2007.cl_8_4_2_2_tau_b_Simple_postcritical(lambda_w, fy)
            
            # Display Lambda_w
            lambda_eq = Math(inline=True)
            lambda_eq.append(NoEscape(r'\begin{aligned}\\'))
            lambda_eq.append(NoEscape(r'\lambda_w &= \sqrt{\dfrac{f_{yw}}{\sqrt{3} \tau_{cr,e}}}\\\\'))
            lambda_eq.append(NoEscape(rf'&= \sqrt{{\dfrac{{{fy:.2f}}}{{\sqrt{{3}} \times {tau_crc:.2f}}}}}\\\\'))
            lambda_eq.append(NoEscape(rf'&= {lambda_w:.3f}\\'))
            lambda_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2]}\\'))
            lambda_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                NoEscape(r'Web Slenderness'),
                '',
                lambda_eq,
                ''
            ])
            
            if lambda_w <= 0.8:
                tau_b = round(fy / (3**0.5), 2)
                tau_b_eq = Math(inline=True)
                tau_b_eq.append(NoEscape(r'\begin{aligned}\\'))
                tau_b_eq.append(NoEscape(rf'\lambda_w \leq 0.8: \quad \tau_b &= \dfrac{{f_{{yw}}}}{{\sqrt{{3}}}}\\\\'))
                tau_b_eq.append(NoEscape(rf'&= \dfrac{{{fy:.1f}}}{{\sqrt{{3}}}}\\\\'))
                tau_b_eq.append(NoEscape(rf'&= {tau_b:.2f} \text{{ MPa}}\\\\'))
                tau_b_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2, Eq. 1.21]}\\'))
                tau_b_eq.append(NoEscape(r'\end{aligned}'))
            elif 0.8 < lambda_w < 1.2:
                tau_b = round((1 - 0.8 * (lambda_w - 0.8)) * (fy / (3**0.5)), 2)
                tau_b_eq = Math(inline=True)
                tau_b_eq.append(NoEscape(r'\begin{aligned}\\'))
                tau_b_eq.append(NoEscape(r'0.8 < \lambda_w < 1.2: \quad \tau_b &= [1 - 0.8(\lambda_w - 0.8)]\dfrac{f_{yw}}{\sqrt{3}}\\\\'))
                tau_b_eq.append(NoEscape(rf'&= [1 - 0.8({lambda_w:.3f} - 0.8)] \times \dfrac{{{fy:.1f}}}{{\sqrt{{3}}}}\\\\'))
                tau_b_eq.append(NoEscape(rf'&= {tau_b:.2f} \text{{ MPa}}\\\\'))
                tau_b_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2, Eq. 1.21]}\\'))
                tau_b_eq.append(NoEscape(r'\end{aligned}'))
            else:
                tau_b = round(fy / (3**0.5 * lambda_w), 2)
                tau_b_eq = Math(inline=True)
                tau_b_eq.append(NoEscape(r'\begin{aligned}\\'))
                tau_b_eq.append(NoEscape(r'\lambda_w \geq 1.2: \quad \tau_b &= \dfrac{f_{yw}}{\sqrt{3}\lambda_w}\\\\'))
                tau_b_eq.append(NoEscape(rf'&= \dfrac{{{fy:.1f}}}{{\sqrt{{3}} \times {lambda_w:.3f}}}\\\\'))
                tau_b_eq.append(NoEscape(rf'&= {tau_b:.2f} \text{{ MPa}}\\\\'))
                tau_b_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2]}\\'))
                tau_b_eq.append(NoEscape(r'\end{aligned}'))
            
            report_check.append([
                'Design Shear Stress',
                '',
                tau_b_eq,
                ''
            ])
            
            # Source V_cr from the design's authoritative value (pg_obj.V_cr, in N)
            # so this row matches the Vertical Anchor Force row and the design-pref
            # textbox. Recomputing round(Avw*tau_b/1000, 2) here uses the already-
            # rounded display factors and drifts by ~0.01 kN. Fall back to the
            # recomputed value if V_cr was never set (report without a shear check).
            _v_cr_pg = getattr(pg_obj, 'V_cr', 0) or 0
            V_cr_val = round(_v_cr_pg / 1000, 2) if _v_cr_pg else round(Avw * tau_b / 1000, 2)

            Vcr_eq = Math(inline=True)
            Vcr_eq.append(NoEscape(r'\begin{aligned}\\'))
            Vcr_eq.append(NoEscape(r'V_{cr} &= A_{vw} \times \tau_b\\\\'))
            Vcr_eq.append(NoEscape(rf'&= {Avw:.2f} \times {tau_b:.2f}\\\\'))
            Vcr_eq.append(NoEscape(rf'&= {V_cr_val:.2f} \text{{ kN}}\\\\'))
            Vcr_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2]}\\'))
            Vcr_eq.append(NoEscape(r'\end{aligned}'))
            
            report_check.append([
                'Shear Buckling Resistance',
                '',
                Vcr_eq,
                ''
            ])

            if shear_method == 'Tension Field Action':
                # --- TENSION FIELD ACTION REPORTING ---
                
                # Recalculate Tension Field parameters
                V_cr = IS800_2007.cl_8_4_2_2_Vcr_Simple_postcritical(tau_b, Avw)
                
                # We need M_applied (calculated/user) but for calculation of N_f, shear.py uses load.moment (N-mm)
                # Ensure units are correct. M_applied earlier is in kNm.
                # tension_field_unequal_I_corrected expects M in N-mm
                M_design_Nmm = M_applied * 1e6 
                
                Nf_val = M_design_Nmm / (d_eff + (tf_top + tf_bot) / 2)
                
                phi, Mfr_t, Mfr_b, s_t, s_b, w_tf, psi, fv, V_tf_val = tension_field_unequal_I_corrected(
                    c_val, d_eff, tw, fy, bf_top, tf_top, bf_bot, tf_bot, Nf_val, gamma_m0, Avw, tau_b
                )
                
                V_tf_final = round(V_tf_val / 1000, 2)
                
                # 1. Tension Field Angle (phi) - DDCL Eq 1.29
                phi_eq = Math(inline=True)
                phi_eq.append(NoEscape(r'\begin{aligned}\\'))
                phi_eq.append(NoEscape(r'\phi &= \tan^{-1} \left( \dfrac{d}{c} \right)\\\\'))
                phi_eq.append(NoEscape(rf'&= \tan^{{-1}} \left( \dfrac{{{d_eff:.1f}}}{{{c_val:.1f}}} \right)\\\\'))
                phi_eq.append(NoEscape(rf'&= {phi:.2f}^\circ\\'))
                phi_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2a]}\\'))
                phi_eq.append(NoEscape(r'\end{aligned}'))
                
                report_check.append([
                    NoEscape(r'Tension Field Angle'),
                    '',
                    phi_eq,
                    ''
                ])
                
                # 2. Width of Tension Field (w_tf) - DDCL Eq 1.30
                # w_tf = d*cos(phi) + (c - sc - st)*sin(phi)
                # Note: 'sc' in code is 's_b' (anchor length bottom/compression?) or s_t/s_b generically
                # The function returns s_t (top) and s_b (bottom). DDCL uses sc and st.
                # Just show the formula with values.
                
                wtf_eq = Math(inline=True)
                wtf_eq.append(NoEscape(r'\begin{aligned}\\'))
                wtf_eq.append(NoEscape(r'w_{tf} &= d \cos \phi + (c - s_c - s_t) \sin \phi\\\\'))
                wtf_eq.append(NoEscape(rf'&= {d_eff:.1f} \cos({phi:.2f}) + ({c_val:.1f} - {s_b:.1f} - {s_t:.1f}) \sin({phi:.2f})\\\\'))
                wtf_eq.append(NoEscape(rf'&= {w_tf:.2f} \text{{ mm}}\\'))
                wtf_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2a]}\\'))
                wtf_eq.append(NoEscape(r'\end{aligned}'))
                
                report_check.append([
                    NoEscape(r'Width of Tension Field'),
                    '',
                    wtf_eq,
                    ''
                ])
                
                # 3. Yield Strength of Tension Field (fv) - DDCL Eq 1.31
                # fv = sqrt(fy^2 - 3*tau_b^2 + psi^2) - psi
                # psi = 1.5 * tau_b * sin(2phi)
                
                fv_eq = Math(inline=True)
                fv_eq.append(NoEscape(r'\begin{aligned}\\'))
                fv_eq.append(NoEscape(r'\psi &= 1.5 \tau_b \sin(2\phi)\\\\'))
                fv_eq.append(NoEscape(rf'&= 1.5 \times {tau_b:.2f} \times \sin(2 \times {phi:.2f}) = {psi:.2f}\\\\'))
                fv_eq.append(NoEscape(r'f_v &= \sqrt{f_{yw}^2 - 3 \tau_b^2 + \psi^2} - \psi\\\\'))
                fv_eq.append(NoEscape(rf'&= \sqrt{{{fy:.1f}^2 - 3({tau_b:.2f})^2 + ({psi:.2f})^2}} - {psi:.2f}\\\\'))
                fv_eq.append(NoEscape(rf'&= {fv:.2f} \text{{ MPa}}\\'))
                fv_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2a]}\\'))
                fv_eq.append(NoEscape(r'\end{aligned}'))
                
                report_check.append([
                    NoEscape(r'Yield Strength of Web'),
                    '',
                    fv_eq,
                    ''
                ])
                
                # 4. Design Shear Strength (V_tf) - DDCL Eq 1.28
                vtf_eq = Math(inline=True)
                vtf_eq.append(NoEscape(r'\begin{aligned}\\'))
                vtf_eq.append(NoEscape(r'V_{tf} &= A_{vm} \tau_b + 0.9 w_{tf} t_w f_v \sin \phi\\\\')) # A_vm typically Avw
                vtf_eq.append(NoEscape(rf'&= {Avw:.2f} \times {tau_b:.2f} + 0.9 \times {w_tf:.2f} \times {tw:.1f} \times {fv:.2f} \times \sin({phi:.2f})\\\\')) 
                vtf_eq.append(NoEscape(rf'&= {V_tf_final:.2f} \text{{ kN}}\\'))
                vtf_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2a]}\\'))
                vtf_eq.append(NoEscape(r'\end{aligned}'))
                
                shear_status = 'Pass' if shear_flag1 else 'Fail'
                
                report_check.append([
                    NoEscape(r'Design Shear Strength'),
                    f'{V_applied:.2f}', # Applied Load
                    vtf_eq,
                    shear_status
                ])

        # Web crippling
        if hasattr(pg_obj, 'F_q') and pg_obj.F_q not in [None, 'NA', 0]:
            Fq = round(pg_obj.F_q / 1000, 2)
            b1 = getattr(pg_obj, 'b1', 0)
            bearing_note = ""
            if b1 <= 0 or b1 < pg_obj.web_thickness * 2:
                bearing_note = " (min. assumed)"

            fq_eq = Math(inline=True)
            fq_eq.append(NoEscape(r'\begin{aligned}\\'))
            
            # Calculate n2 for display purpose if not explicitly available, based on Fq equation
            tf_used = min(tf_top, tf_bot) if tf_top > 0 and tf_bot > 0 else (tf_top or tf_bot)
            n2_disp = 2.5 * tf_used
            
            fq_eq.append(NoEscape(r'n_2 &= 2.5 \times t_f\\\\'))
            fq_eq.append(NoEscape(rf'&= 2.5 \times {tf_used:.1f} = {n2_disp:.1f} \text{{ mm}}\\\\'))
            
            fq_eq.append(NoEscape(r'F_q &= \dfrac{(b_1 + n_2) t_w f_y}{\gamma_{m0}}\\\\'))
            fq_eq.append(NoEscape(rf'&= \dfrac{{({b1:.1f} + {n2_disp:.1f}) \times {tw:.1f} \times {fy:.1f}}}{{{gamma_m0}}}\\\\'))
            fq_eq.append(NoEscape(rf'&= {Fq:.2f} \text{{ kN}}\\'))
            fq_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.7.1.1]}\\'))
            fq_eq.append(NoEscape(r'\end{aligned}'))

            fq_status = 'Pass' if shear_flag3 else 'Fail'

            report_check.append([
                NoEscape(r'Web Crippling Strength'),
                '',
                fq_eq,
                fq_status
            ])

        # ==================== MOMENT CAPACITY CHECK ====================
        report_check.append(['SubSection', 'Moment Capacity Check', table_format])

        # READ Md from pg_obj
        Md_val = getattr(pg_obj, 'Md', 0)
        Md = round(Md_val * 1e-6, 2) if Md_val and Md_val > 0 else 0

        Zp_val = getattr(pg_obj, 'plast_sec_mod_z', 0)
        Zp = round(Zp_val * 1e-3, 2) if Zp_val and Zp_val > 0 else 0

        Ze_val = getattr(pg_obj, 'elast_sec_mod_z', 0)
        Ze = round(Ze_val * 1e-3, 2) if Ze_val and Ze_val > 0 else 0

        # beta_b per IS 800:2007 Cl.8.2.1.2 — mirrors corrected_design_bending_strength()
        # and moment_capacity_laterally_unsupported() in checks/moment.py:
        #   Plastic/Compact -> 1.0 ; Semi-Compact -> Ze/Zp.
        # (The old code read a non-existent 'betab' attribute and always fell back to 1.0.)
        if section_class in ['Plastic', 'Compact']:
            beta_b = 1.0
        else:
            beta_b = round(Ze_val / Zp_val, 3) if Zp_val else 1.0

        if section_class in ['Plastic', 'Compact']:
            Z_used = Zp
            Z_label = 'Z_{pz}'
        else:
            Z_used = Ze
            Z_label = 'Z_{ez}'

        # Zp Derivation
        if section_class in ['Plastic', 'Compact']:
            zp_eq = Math(inline=True)
            zp_eq.append(NoEscape(r'\begin{aligned}\\'))
            
            # Plastic neutral axis from the bottom face (divides the section into two
            # equal areas). Computed inline here — Unsymmetrical_I_Section_Properties
            # exposes only calc_PlasticModulusZ, not a standalone PNA method.
            _h_w = D - tf_top - tf_bot
            _A_top = bf_top * tf_top
            _A_bot = bf_bot * tf_bot
            _A_web = _h_w * tw
            _A_total = _A_top + _A_bot + _A_web
            _half_area = _A_total / 2.0
            if _A_bot >= _half_area:
                y_p = _half_area / bf_bot if bf_bot else 0
            elif _A_bot + _A_web >= _half_area:
                y_p = tf_bot + (_half_area - _A_bot) / tw if tw else tf_bot
            else:
                y_p = D - (_A_total - _half_area) / bf_top if bf_top else D
            zp_eq.append(NoEscape(r'y_p &= \text{Plastic Neutral Axis from bottom}\\\\'))
            zp_eq.append(NoEscape(rf'&= {y_p:.2f} \text{{ mm}}\\\\'))

            # Full derivation: Z_pz = sum of (area x distance from PNA to its centroid).
            # For the common case where the PNA lies in the web, the section splits into
            # four parts about y_p (bottom flange, web-below, web-above, top flange).
            if tf_bot <= y_p <= (D - tf_top):
                _y_bar_bf = tf_bot / 2.0                       # bottom flange centroid from bottom
                _y_bar_tf = D - tf_top / 2.0                   # top flange centroid from bottom
                _A_web_below = (y_p - tf_bot) * tw
                _A_web_above = (D - tf_top - y_p) * tw
                _lever_bf = abs(y_p - _y_bar_bf)
                _lever_wb = (y_p - tf_bot) / 2.0
                _lever_wa = (D - tf_top - y_p) / 2.0
                _lever_tf = abs(_y_bar_tf - y_p)
                # contributions in x10^3 mm^3 (consistent with the printed Zp)
                _c_bf = _A_bot * _lever_bf / 1e3
                _c_wb = _A_web_below * _lever_wb / 1e3
                _c_wa = _A_web_above * _lever_wa / 1e3
                _c_tf = _A_top * _lever_tf / 1e3
                zp_eq.append(NoEscape(r'Z_{pz} &= \sum A_i \, |\bar{y}_i - y_p| \quad (\text{about PNA})\\\\'))
                zp_eq.append(NoEscape(
                    rf'&= \underset{{\text{{bot fl.}}}}{{{_A_bot:.0f} \times {_lever_bf:.1f}}}'
                    rf' + \underset{{\text{{web below}}}}{{{_A_web_below:.0f} \times {_lever_wb:.1f}}}\\\\'))
                zp_eq.append(NoEscape(
                    rf'&\quad + \underset{{\text{{web above}}}}{{{_A_web_above:.0f} \times {_lever_wa:.1f}}}'
                    rf' + \underset{{\text{{top fl.}}}}{{{_A_top:.0f} \times {_lever_tf:.1f}}}\\\\'))
                zp_eq.append(NoEscape(
                    rf'&= {_c_bf:.2f} + {_c_wb:.2f} + {_c_wa:.2f} + {_c_tf:.2f}\\\\'))
                zp_eq.append(NoEscape(rf'&= {Zp:.2f} \times 10^3 \text{{ mm}}^3\\\\'))
            else:
                zp_eq.append(NoEscape(r'Z_{pz} &= \text{Plastic Modulus about major axis}\\\\'))
                zp_eq.append(NoEscape(rf'&= {Zp:.2f} \times 10^3 \text{{ mm}}^3\\\\'))
            zp_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                NoEscape(r'Plastic Section Modulus'),
                '',
                zp_eq,
                ''
            ])

        # Beta_b
        beta_eq = Math(inline=True)
        beta_eq.append(NoEscape(r'\begin{aligned}\\'))
        beta_eq.append(NoEscape(rf'\beta_b &= {beta_b:.2f}\\'))
        beta_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            NoEscape(r'$\beta_b$'),
            '',
            beta_eq,
            ''
        ])

        # Design moment capacity — reconstruct the governing case so the shown steps
        # reproduce pg_obj.Md (the value printed on the final line). Mirrors
        # checks/moment.py: laterally-supported uses beta_b*Zp*fy/gm0 capped at
        # cap*Ze*fy/gm0; laterally-unsupported uses Z*fbd (no beta_b, IS Cl.8.2.2);
        # high shear (V>0.6Vd) reduces to Mdv (Cl.9.2.2).
        support_type = getattr(pg_obj, 'support_type', '')
        support_condition = getattr(pg_obj, 'support_condition', 'Simply Supported')
        cap_factor = 1.5 if support_condition == 'Cantilever' else 1.2
        # The Mdv high-shear check in checks/moment.py uses the PLASTIC shear capacity
        # V_d = A_vg*fy/(sqrt(3)*gm0), NOT the shear-buckling resistance stored in
        # pg_obj.V_d (which is overwritten by the shear check). Recompute it here so the
        # displayed beta and Mdv reproduce pg_obj.Md.
        _Vd_pl_kN = ((D - tf_top - tf_bot) * tw * fy) / (math.sqrt(3) * gamma_m0) / 1e3
        high_shear = _Vd_pl_kN > 0 and V_applied > 0.6 * _Vd_pl_kN

        md_eq = Math(inline=True)
        md_eq.append(NoEscape(r'\begin{aligned}\\'))

        if 'Unsupported' in support_type:
            # Laterally unsupported: Md = Z * f_bd  (Z = Zp for plastic/compact, Ze otherwise)
            fbd_lt = getattr(pg_obj, 'fbd_lt', 0)
            md_eq.append(NoEscape(rf'M_d &= {Z_label}\, f_{{bd}}\\\\'))
            md_eq.append(NoEscape(
                rf'&= {Z_used:.2f}\times 10^3 \times {fbd_lt:.2f} \times 10^{{-6}}\\\\'))
            if high_shear:
                md_eq.append(NoEscape(r'&\text{(reduced for high shear, } V>0.6V_d\text{)}\\\\'))
            md_eq.append(NoEscape(rf'&= {Md:.2f} \text{{ kN-m}}\\\\'))
            md_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.2.2]}\\'))
        elif high_shear:
            # Laterally supported, high shear: Mdv per Cl.9.2.2
            _Aw = (D - tf_top - tf_bot) * tw
            _Zfd = Zp_val - (_Aw * D / 4.0)                 # mm^3
            _beta_hs = (2 * V_applied / _Vd_pl_kN - 1) ** 2
            _Mfd = _Zfd * fy / gamma_m0 * 1e-6              # kN-m
            _Md_pl = Zp_val * fy / gamma_m0 * 1e-6          # kN-m (full plastic)
            md_eq.append(NoEscape(r'&\text{High shear } (V > 0.6\, V_d):\\\\'))
            md_eq.append(NoEscape(r'M_{dv} &= M_d - \beta (M_d - M_{fd})\\\\'))
            md_eq.append(NoEscape(
                rf'&= {_Md_pl:.2f} - {_beta_hs:.3f}\,({_Md_pl:.2f} - {_Mfd:.2f})\\\\'))
            md_eq.append(NoEscape(rf'&= {Md:.2f} \text{{ kN-m}}\\\\'))
            md_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.9.2.2]}\\'))
        else:
            # Laterally supported, low shear: Md = min(beta_b*Zp*fy/gm0, cap*Ze*fy/gm0)
            _Md_base = beta_b * Zp_val * fy / gamma_m0 * 1e-6   # kN-m
            _Md_limit = cap_factor * Ze_val * fy / gamma_m0 * 1e-6  # kN-m
            md_eq.append(NoEscape(rf'M_d &= \dfrac{{\beta_b\, Z_{{pz}}\, f_y}}{{\gamma_{{m0}}}}'
                                  rf' = \dfrac{{{beta_b} \times {Zp:.2f}\times10^3 \times {fy}}}{{{gamma_m0}}}\times10^{{-6}}\\\\'))
            md_eq.append(NoEscape(rf'&= {_Md_base:.2f} \text{{ kN-m}}\\\\'))
            md_eq.append(NoEscape(rf'M_{{d,lim}} &= \dfrac{{{cap_factor}\, Z_{{ez}}\, f_y}}{{\gamma_{{m0}}}}'
                                  rf' = {_Md_limit:.2f} \text{{ kN-m}}\\\\'))
            md_eq.append(NoEscape(rf'M_d &= \min(M_d,\, M_{{d,lim}}) = {Md:.2f} \text{{ kN-m}}\\\\'))
            md_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.2.1.2]}\\'))

        md_eq.append(NoEscape(r'\end{aligned}'))

        moment_status = 'Pass' if moment_checks else 'Fail'

        report_check.append([
            NoEscape(r'Design Moment Capacity'),
            NoEscape(rf'{M_applied:.2f}\text{{ kN-m}}'),
            md_eq,
            moment_status
        ])

        # ==================== LATERAL TORSIONAL BUCKLING ====================
        support_type = getattr(pg_obj, 'support_type', '')
        if support_type in ['Major Laterally Unsupported', 'Minor Laterally Unsupported']:
            report_check.append(['SubSection', 'Lateral Torsional Buckling Check', table_format])

            L_eff = getattr(pg_obj, 'effective_length', 0)
            Mcr_val = getattr(pg_obj, 'M_cr', 0)
            Mcr = round(Mcr_val * 1e-6, 2) if Mcr_val and Mcr_val > 0 else 'NA'
            lambda_LT = round(getattr(pg_obj, 'lambda_lt', 0), 3) if hasattr(pg_obj, 'lambda_lt') else 'NA'
            chi_LT = round(getattr(pg_obj, 'X_lt', 1.0), 3) if hasattr(pg_obj, 'X_lt') else 'NA'
            fbd = round(getattr(pg_obj, 'fbd_lt', 0), 2) if hasattr(pg_obj, 'fbd_lt') else 'NA'

            # Effective length
            leff_eq = Math(inline=True)
            leff_eq.append(NoEscape(r'\begin{aligned}\\'))
            leff_eq.append(NoEscape(rf'L_{{LT}} &= {L_eff:.1f} \text{{ mm}}\\'))
            leff_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Table 14]}\\'))
            leff_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                NoEscape(r'Effective Length'),
                '',
                leff_eq,
                ''
            ])

            # Critical moment
            if Mcr != 'NA':
                # Calculate properties for Mcr breakdown
                try:
                    Iy = Unsymmetrical_I_Section_Properties.calc_MomentOfAreaY(D, bf_top, bf_bot, tw, tf_top, tf_bot)
                    # Mcr,z (Euler) in kNm
                    # Mcr_z = (pi^2 * E * Iy) / L_LT^2
                    if L_eff > 0:
                        Mcr_z_Nmm = (math.pi**2 * E * Iy) / (L_eff**2)
                        Mcr_z = Mcr_z_Nmm * 1e-6
                    else:
                        Mcr_z = 0

                    # Back-calculate Mcr,T -> Mcr = sqrt(Mcr_z * Mcr_T) => Mcr_T = Mcr^2 / Mcr_z
                    if Mcr_z > 0:
                         Mcr_T = (Mcr)**2 / Mcr_z
                    else:
                         Mcr_T = 0
                except Exception as m_e:
                    # Fallback if calc fails
                    Mcr_z = 0
                    Mcr_T = 0
                
                mcr_eq = Math(inline=True)
                mcr_eq.append(NoEscape(r'\begin{aligned}\\'))
                mcr_eq.append(NoEscape(r'M_{cr} &= \sqrt{M_{cr,z} \times M_{cr,T}}\\'))
                if Mcr_z > 0 and Mcr_T > 0:
                     mcr_eq.append(NoEscape(rf'&= \sqrt{{{Mcr_z:.2f} \times {Mcr_T:.2f}}}\\'))
                mcr_eq.append(NoEscape(rf'&= {Mcr:.2f} \text{{ kN-m}}\\'))
                mcr_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Annex E]}\\'))
                mcr_eq.append(NoEscape(r'\end{aligned}'))

                report_check.append([
                    NoEscape(r'Elastic Critical Moment'),
                    '',
                    mcr_eq,
                    ''
                ])

            # Lambda_LT
            if lambda_LT != 'NA':
                lambda_eq = Math(inline=True)
                lambda_eq.append(NoEscape(r'\begin{aligned}\\'))
                lambda_eq.append(NoEscape(rf'\lambda_{{LT}} &= {lambda_LT:.3f}\\'))
                lambda_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.2.2]}\\'))
                lambda_eq.append(NoEscape(r'\end{aligned}'))

                report_check.append([
                    NoEscape(r'Slenderness Ratio'),
                    '',
                    lambda_eq,
                    ''
                ])

            # f_bd
            if fbd != 'NA' and chi_LT != 'NA':
                fbd_eq = Math(inline=True)
                fbd_eq.append(NoEscape(r'\begin{aligned}\\'))
                fbd_eq.append(NoEscape(r'f_{bd} &= \dfrac{\chi_{LT} \times f_y}{\gamma_{m0}}\\'))
                fbd_eq.append(NoEscape(rf'&= \dfrac{{{chi_LT:.3f} \times {fy}}}{{{gamma_m0}}}\\\\'))
                fbd_eq.append(NoEscape(rf'&= {fbd:.2f} \text{{ MPa}}\\\\'))
                fbd_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.2.2]}\\'))
                fbd_eq.append(NoEscape(r'\end{aligned}'))

                report_check.append([
                    NoEscape(r'Design Bending Strength'),
                    '',
                    fbd_eq,
                    ''
                ])

        # ==================== DEFLECTION CHECK ====================
        report_check.append(['SubSection', 'Deflection Check', table_format])

        defl_val = getattr(pg_obj, 'deflection_criteria', 600)
        try:
             defl_limit_ratio = float(defl_val)
             if defl_limit_ratio <= 0:
                 defl_limit_ratio = 600
        except (ValueError, TypeError):
             defl_limit_ratio = 600

        if L > 0:

            # Allowable deflection
            delta_allow = round(L / defl_limit_ratio, 2)

            allow_eq = Math(inline=True)
            allow_eq.append(NoEscape(r'\begin{aligned}\\'))
            allow_eq.append(NoEscape(rf'\delta_{{allow}} &= \dfrac{{L}}{{{defl_limit_ratio}}}\\\\'))
            allow_eq.append(NoEscape(rf'&= \dfrac{{{L:.1f}}}{{{defl_limit_ratio}}}\\\\'))
            allow_eq.append(NoEscape(rf'&= {delta_allow:.2f} \text{{ mm}}\\\\'))
            allow_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Table 6]}\\'))
            allow_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                NoEscape(r'Allowable Deflection'),
                '',
                allow_eq,
                ''
            ])

            # Actual deflection
            delta_actual_str = getattr(pg_obj, 'calculated_deflection', 'NA')
            if delta_actual_str not in ['NA', 'Skipped']:
                try:
                    delta_actual = round(float(delta_actual_str), 2)

                    # Calculate Iz for formula display
                    try:
                        Iz_mm4 = Unsymmetrical_I_Section_Properties.calc_MomentOfAreaZ(
                            D, bf_top, bf_bot, tw, tf_top, tf_bot
                        )
                    except:
                        Iz_mm4 = 1

                    # Determine deflection formula based on load case
                    load_case = getattr(pg_obj, 'loading_case', 'Uniform Loading with pinned-pinned support')
                    M_Nmm = M_applied * 1e6
                    if load_case == 'Uniform Loading with fixed-fixed support':
                        formula_sym = r'\delta &= \dfrac{M L^2}{32 E I_{z}}'
                        formula_val = rf'&= \dfrac{{{M_applied:.2f} \times 10^6 \times {L:.1f}^2}}{{32 \times {E} \times {Iz_mm4:.2e}}}'
                    elif load_case == 'Concentrate Load with pinned-pinned support':
                        formula_sym = r'\delta &= \dfrac{M L^2}{12 E I_{z}}'
                        formula_val = rf'&= \dfrac{{{M_applied:.2f} \times 10^6 \times {L:.1f}^2}}{{12 \times {E} \times {Iz_mm4:.2e}}}'
                    elif load_case == 'Concentrate load with fixed-fixed support':
                        formula_sym = r'\delta &= \dfrac{M L^2}{24 E I_{z}}'
                        formula_val = rf'&= \dfrac{{{M_applied:.2f} \times 10^6 \times {L:.1f}^2}}{{24 \times {E} \times {Iz_mm4:.2e}}}'
                    else: # Default UDL pinned-pinned
                        formula_sym = r'\delta &= \dfrac{5 M L^2}{48 E I_{z}}'
                        formula_val = rf'&= \dfrac{{5 \times {M_applied:.2f} \times 10^6 \times {L:.1f}^2}}{{48 \times {E} \times {Iz_mm4:.2e}}}'

                    actual_eq = Math(inline=True)
                    actual_eq.append(NoEscape(r'\begin{aligned}\\'))
                    actual_eq.append(NoEscape(formula_sym + r'\\\\'))
                    actual_eq.append(NoEscape(formula_val + r'\\\\'))
                    actual_eq.append(NoEscape(rf'&= {delta_actual:.2f} \text{{ mm}}\\\\'))
                    actual_eq.append(NoEscape(r'&\text{[Standard beam deflection formula]}'))
                    actual_eq.append(NoEscape(r'\end{aligned}'))

                    defl_status = 'Pass' if defl_check else 'Fail'
                    report_check.append([
                        'Actual Deflection',
                        NoEscape(rf'{delta_allow:.2f} \text{{ mm}}'), 
                        actual_eq,
                        defl_status
                    ])
                except (ValueError, TypeError):
                    pass

        # ==================== WELD DESIGN ====================
        report_check.append(['SubSection', 'Weld Design', table_format])

        # Calculate fwd
        fwd = fu / (math.sqrt(3) * 1.25)
        fwd_eq = Math(inline=True)
        fwd_eq.append(NoEscape(r'\begin{aligned}\\'))
        fwd_eq.append(NoEscape(r'f_{wd} &= \dfrac{f_u}{\sqrt{3} \times \gamma_{mw}}\\\\'))
        fwd_eq.append(NoEscape(rf'&= \dfrac{{{fu}}}{{\sqrt{{3}} \times 1.25}}\\\\'))
        fwd_eq.append(NoEscape(rf'&= {fwd:.2f} \text{{ MPa}}\\\\'))
        fwd_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.10.5.7.1.1]}\\'))
        fwd_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            'Weld Design Stress',
            '',
            fwd_eq,
            ''
        ])

        V_N = V_applied * 1e3
        sf = shear_stress_unsym_I(V_N, bf_top, tf_top, bf_bot, tf_bot, tw, D - tf_top - tf_bot)
        # shear_stress_unsym_I returns shear flow in the same force unit it is given.
        # V_N is in Newtons, so the returned value is already N/mm (the dict key name is
        # misleading). Do NOT multiply by 1e3 again or the weld leg inflates 1000x.
        q_top = sf['q_top_kN_per_mm'] # N/mm
        t_req_top = q_top / fwd
        a_req_top = t_req_top * math.sqrt(2)

        A_top = bf_top * tf_top
        y_bar_top = (D - tf_top / 2.0) - sf['y_na_mm']
        Iz_sf = sf['I_z_mm4']

        sf_eq = Math(inline=True)
        sf_eq.append(NoEscape(r'\begin{aligned}\\'))
        sf_eq.append(NoEscape(r'q_{top} &= \dfrac{V A y_{bar}}{I_z}\\\\'))
        sf_eq.append(NoEscape(
            rf'&= \dfrac{{{V_N:.2e} \times {A_top:.2f} \times {y_bar_top:.2f}}}'
            rf'{{{Iz_sf:.2e}}}\\\\'))
        sf_eq.append(NoEscape(rf'&= {q_top:.2f} \text{{ N/mm}}\\\\'))
        sf_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            'Shear Flow (Top Flange)',
            '',
            sf_eq,
            ''
        ])

        req_weld_eq = Math(inline=True)
        req_weld_eq.append(NoEscape(r'\begin{aligned}\\'))
        req_weld_eq.append(NoEscape(r't_{req} &= \dfrac{q_{top}}{f_{wd}}\\\\'))
        req_weld_eq.append(NoEscape(rf'&= \dfrac{{{q_top:.2f}}}{{{fwd:.2f}}}\\\\'))
        req_weld_eq.append(NoEscape(rf'&= {t_req_top:.2f} \text{{ mm}}\\\\'))
        req_weld_eq.append(NoEscape(r's_{req} &= t_{req} \times \sqrt{2}\\\\'))
        req_weld_eq.append(NoEscape(rf'&= {a_req_top:.2f} \text{{ mm}}\\\\'))
        req_weld_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            'Required Weld Leg (Top)',
            '',
            req_weld_eq,
            ''
        ])

        weld_top = getattr(pg_obj, 'atop', 0)
        weld_bot = getattr(pg_obj, 'abot', 0)
        t_min = min(tw, tf_top, tf_bot) if tw > 0 and tf_top > 0 and tf_bot > 0 else 0
        weld_stiff = getattr(pg_obj, 'weld_stiff', None)

        # Minimum weld size per IS 800:2007 Table 21
        if t_min < 10:
            s_min = 3
        elif t_min <= 20:
            s_min = 5
        else:
            s_min = 6

        minweld_eq = Math(inline=True)
        minweld_eq.append(NoEscape(r'\begin{aligned}\\'))
        minweld_eq.append(NoEscape(rf'\text{{Thinner plate}} &= {t_min:.1f} \text{{ mm}}'))
        minweld_eq.append(NoEscape(r'\text{[Ref: IS 800:2007, Table 21]}\\'))
        minweld_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            'Minimum Weld Size',
            '',
            NoEscape(rf'{round(s_min, 1):.1f}\text{{ mm}}'),
            ''
        ])

        # Weld sizes - design outputs
        if weld_top > 0:
            wtop_eq = Math(inline=True)
            wtop_eq.append(NoEscape(r'\begin{aligned}\\'))
            wtop_eq.append(NoEscape(rf's_{{top}} &= {round(weld_top, 1):.1f} \text{{ mm}}\\'))
            wtop_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                'Weld Size - Web to Top Flange',
                '',
                NoEscape(rf'{round(weld_top, 1):.1f} \text{{ mm}}'),
                ''
            ])

        if weld_bot > 0:
            wbot_eq = Math(inline=True)
            wbot_eq.append(NoEscape(r'\begin{aligned}\\'))
            wbot_eq.append(NoEscape(rf's_{{bot}} &= {round(weld_bot, 1):.1f} \text{{ mm}}\\'))
            wbot_eq.append(NoEscape(r'\end{aligned}'))

            report_check.append([
                'Weld Size - Web to Bottom Flange',
                '',
                NoEscape(rf'{round(weld_bot, 1):.1f} \text{{ mm}}'),
                ''
            ])

        if weld_stiff and weld_stiff not in [None, 'NA', 0, '']:
            weld_stiff_val = float(weld_stiff)
            if weld_stiff_val > 0:
                wstiff_eq = Math(inline=True)
                wstiff_eq.append(NoEscape(r'\begin{aligned}'))
                wstiff_eq.append(NoEscape(rf's_{{stiff}} &= {round(weld_stiff_val, 1):.1f} \text{{ mm}}'))
                wstiff_eq.append(NoEscape(r'\end{aligned}'))

                report_check.append([
                    'Weld Size - Stiffener to Web',
                    '',
                    NoEscape(rf'{round(weld_stiff_val, 1):.1f} \text{{ mm}}'),
                    ''
                ])




        # ==================== INTERMEDIATE STIFFENER - SECTION 1.5.1 ====================
        # Web philosophy is the single source of truth for intermediate stiffeners:
        # 'Thick Web without ITS' -> no intermediate stiffener section at all.
        show_int_stiff = web_philosophy != 'Thick Web without ITS'
        if show_int_stiff:
            report_check.append(['SubSection', 'Intermediate Stiffener', table_format])

            if d > 0:
                c_d_ratio = round(c / d, 3)
                sqrt_2 = 1.414
            
                if c_d_ratio >= sqrt_2:
                    I_s_min = round(0.75 * d * (tw**3), 2)
                
                    I_s_eq = Math(inline=True)
                    I_s_eq.append(NoEscape(r'\begin{aligned}\\'))
                    I_s_eq.append(NoEscape(rf'\text{{Since }} \dfrac{{c}}{{d}} &= {c_d_ratio:.3f} \geq \sqrt{{2}}\\\\'))
                    I_s_eq.append(NoEscape(r'I_s &\geq 0.75 \, d \, t_w^3\\\\'))
                    I_s_eq.append(NoEscape(rf'&\geq 0.75 \times {d:.1f} \times ({tw:.1f})^3\\\\'))
                    I_s_eq.append(NoEscape(rf'&\geq {I_s_min:.2f} \text{{ mm}}^4\\\\'))
                    I_s_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.7.1.2, Eq. 1.17]}\\'))
                    I_s_eq.append(NoEscape(r'\end{aligned}'))
                else:
                    # condition_status = rf'Since \dfrac{{c}}{{d}} = {c_d_ratio:.3f} < \sqrt{{2}}'
                    # I_s >= 1.5 d^3 tw^3 / c^2 (IS 800:2007 Cl.8.7.1.2). Guard against a
                    # zero stiffener spacing (no intermediate stiffener) to avoid ZeroDivisionError.
                    I_s_min = round((1.5 * (d**3) * (tw**3)) / (c**2), 2) if c > 0 else 0
                
                    I_s_eq = Math(inline=True)
                    I_s_eq.append(NoEscape(r'\begin{aligned}\\'))
                    I_s_eq.append(NoEscape(rf'\text{{Since }} \dfrac{{c}}{{d}} &= {c_d_ratio:.3f} < \sqrt{{2}}\\\\'))
                    I_s_eq.append(NoEscape(r'I_s &\geq 1.5 \, \dfrac{d^3 t_w^3}{c^2}\\\\'))
                    I_s_eq.append(NoEscape(rf'&\geq 1.5 \times \dfrac{{({d:.1f})^3 \times ({tw:.1f})^3}}{{({c:.1f})^2}}\\\\'))
                    I_s_eq.append(NoEscape(rf'&\geq {I_s_min:.2f} \text{{ mm}}^4\\\\'))
                    I_s_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.7.1.2, Eq. 1.18]}\\'))
                    I_s_eq.append(NoEscape(r'\end{aligned}'))
            
                report_check.append([
                    'Minimum Moment of Inertia',
                    '',
                    I_s_eq,
                    ''
                ])
            
                mu = 0.3
                tau_crc = round((kv * (3.14159**2) * E) / (12 * (1 - mu**2) * ((d/tw)**2)), 2)
            
                tau_crc_eq = Math(inline=True)
                tau_crc_eq.append(NoEscape(r'\begin{aligned}\\'))
                tau_crc_eq.append(NoEscape(r'\tau_{cr,e} &= \dfrac{K_v \pi^2 E}{12(1-\mu^2)(d/t_w)^2}\\\\'))
                tau_crc_eq.append(NoEscape(rf'&= \dfrac{{{kv:.3f} \times \pi^2 \times {E}}}{{12(1-{mu}^2)({d:.1f}/{tw:.1f})^2}}\\\\'))
                tau_crc_eq.append(NoEscape(rf'&= {tau_crc:.2f} \text{{ MPa}}\\\\'))
                tau_crc_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.4.2.2, Eq. 1.23]}\\'))
                tau_crc_eq.append(NoEscape(r'\end{aligned}'))
            
                report_check.append([
                    'Critical Buckling Stres',  
                    NoEscape(rf'$\mu = {mu}$'),
                    tau_crc_eq,
                    ''
                ])
            

        # ==================== END PANEL STIFFENER - SECTION 1.5.2 ====================
        # End-panel anchor force / tension field is a thin-web concept; omit the whole
        # subsection for 'Thick Web without ITS'.
        show_end_panel = web_philosophy != 'Thick Web without ITS'
        if show_end_panel:
            report_check.append(['SubSection', 'End Panel Stiffener', table_format])

        # Anchor Force Hq
        # Both Vcr (pg_obj.V_cr) and Vp are in Newtons, so the ratio is Vcr/Vp directly.
        Vcr = getattr(pg_obj, 'V_cr', 0)
        Vp = (d * tw * fy) / math.sqrt(3)
        tension_field_developed = Vp > 0 and Vcr < Vp
        if tension_field_developed:
            rad = max(0, 1 - (Vcr / Vp))
            Hq = 1.5 * Vp * math.sqrt(rad)
        else:
            # Vcr >= Vp: the web reaches its plastic shear capacity before buckling,
            # so no tension field develops. The term (1 - Vcr/Vp) would be negative,
            # hence Hq is taken as 0 (IS 800:2007, Cl.8.5.3).
            Hq = 0

        Hq_kN = round(Hq / 1000, 2)
        Vp_kN = round(Vp / 1000, 2)
        Vcr_kN = round(Vcr / 1000, 2)

        Vp_eq = Math(inline=True)
        Vp_eq.append(NoEscape(r'\begin{aligned}\\'))
        Vp_eq.append(NoEscape(r'H_q &= 1.5 V_p \left(1 - \dfrac{V_{cr}}{V_p}\right)^{1/2}\\\\'))
        Vp_eq.append(NoEscape(rf'&= 1.5 \times {Vp_kN:.2f} \left(1 - \dfrac{{{Vcr_kN:.2f}}}{{{Vp_kN:.2f}}}\right)^{{1/2}}\\\\'))
        Vp_eq.append(NoEscape(rf'&= {Hq_kN:.2f} \text{{ kN}}\\\\'))
        if not tension_field_developed:
            Vp_eq.append(NoEscape(r'&\text{Since } V_{cr} \geq V_p,\ H_q \text{ is taken as 0}\\\\'))
            Vp_eq.append(NoEscape(r'&\text{(no tension field develops)}\\\\'))
        Vp_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.5.3]}\\'))
        Vp_eq.append(NoEscape(r'\end{aligned}'))

        if show_end_panel:
            report_check.append([
                'Vertical Anchor Force',
                '',
                Vp_eq,
                ''
            ])

        # Tension Flange Reaction
        Rtf = round(Hq_kN / 2, 2)

        Rtf_eq = Math(inline=True)
        Rtf_eq.append(NoEscape(r'\begin{aligned}\\'))
        Rtf_eq.append(NoEscape(r'R_{tf} &= \dfrac{H_q}{2}\\\\'))
        Rtf_eq.append(NoEscape(rf'&= \dfrac{{{Hq_kN:.2f}}}{{2}}\\\\'))
        Rtf_eq.append(NoEscape(rf'&= {Rtf:.2f} \text{{ kN}}\\\\'))
        Rtf_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.5.3]}\\'))
        Rtf_eq.append(NoEscape(r'\end{aligned}'))

        if show_end_panel:
            report_check.append([
                'Tension Flange Reaction',
                '',
                Rtf_eq,
                ''
            ])

        # Tension Flange Moment
        Mtf = round(Hq_kN * d / 10, 2)

        Mtf_eq = Math(inline=True)
        Mtf_eq.append(NoEscape(r'\begin{aligned}\\'))
        Mtf_eq.append(NoEscape(r'M_{tf} &= \dfrac{H_q \cdot d}{10}\\\\'))
        Mtf_eq.append(NoEscape(rf'&= \dfrac{{{Hq_kN:.2f} \times {d:.1f}}}{{10}}\\\\'))
        Mtf_eq.append(NoEscape(rf'&= {Mtf:.2f} \text{{ kN-mm}}\\\\'))
        Mtf_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.5.3]}\\'))
        Mtf_eq.append(NoEscape(r'\end{aligned}'))

        if show_end_panel:
            report_check.append([
                'Tension Flange Moment',
                '',
                Mtf_eq,
                ''
            ])

        if web_philosophy != "Thick Web without ITS":
            # Calculate end panel stiffener thickness based on tension flange reaction
            # Design stiffener for Rtf (which is Hq/2)
            # Rtf is calculated above as Hq_kN / 2. We convert back to N for stress checks.
            Rtf_N = Hq / 2
            
            # Design stiffener for Rtf
            # Assume stiffener is a pair on both sides of web
            endstiffwidth = getattr(pg_obj, 'end_stiffwidth', 0)
            stiff_width = endstiffwidth 
            
            # Required thickness based on bearing stress
            # σ_bearing = Rtf / (2 × stiff_width × t_stiff) ≤ fy / γm0
            # Solving for t_stiff: t_stiff ≥ (Rtf × γm0) / (2 × stiff_width × fy)
            
            if stiff_width > 0:
                t_req = (Rtf_N * gamma_m0) / (2 * stiff_width * fy)
                
                # Use thickness from pg_obj if available (Optimization source of truth)
                t_provided_obj = getattr(pg_obj, 'end_stiffthickness', 0)
                
                if t_provided_obj and t_provided_obj > 0:
                    pg_obj.endstiffthickness = float(t_provided_obj)
                else:
                    # Fallback design logic if not provided
                    available_thk = [8, 10, 12, 16, 20, 25, 32, 40, 50]
                    
                    endstiffthickness = None
                    for thk in available_thk:
                        if float(thk) >= t_req:
                            pg_obj.endstiffthickness = float(thk)
                            break
                    
                    if pg_obj.endstiffthickness is None:
                        pg_obj.endstiffthickness = float(available_thk[-1])  # Use maximum if all fail
                        logger.warning(f"End stiffener thickness {pg_obj.endstiffthickness}mm may be insufficient")
            else:
                pg_obj.endstiffthickness = 50.0
            
            pg_obj.endpanelstiffenerthickness = pg_obj.endstiffthickness
            logger.info(f"End Panel Stiffener Thickness: {pg_obj.endpanelstiffenerthickness} mm")
        else:
            # Thick web without stiffeners
            pg_obj.endpanelstiffenerthickness = "NA"
            pg_obj.endstiffthickness = 0

    except Exception as e:
        # A failure while building the primary subsections (Classification, Shear,
        # Moment, Deflection, Weld, Intermediate/End-Panel Stiffener) must NOT drop the
        # stiffener sections below. Log and fall through to the guaranteed block.
        logger.error(f"Error preparing primary design-check sections: {str(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")

    # The Longitudinal Stiffener, Stiffener Design Summary and Overall Design Check
    # subsections are built in a separate guarded block so they are always emitted,
    # giving the report a consistent structure regardless of upstream failures.
    try:
        # ==================== LONGITUDINAL STIFFENER - SECTION 1.5.3 ====================
        report_check.append(['SubSection', 'Longitudinal Stiffener', table_format])

        # Calculate epsilon and limits
        epsilon_w = round((250 / fy)**0.5, 3)
        limit_200_eps = round(200 * epsilon_w, 2)
        limit_250_eps = round(250 * epsilon_w, 2)
        limit_400_eps = round(400 * epsilon_w, 2)
        
        d_tw_ratio = round(d / tw, 2)

        # Row 1: Web Thickness Limits (Check for Longitudinal Stiffener Requirement)
        req_check_eq = Math(inline=True)
        req_check_eq.append(NoEscape(r'\begin{aligned}\\'))
        req_check_eq.append(NoEscape(rf'1.&\text{{Transverse Stiffeners only: }}\\'))
        req_check_eq.append(NoEscape((rf'&\dfrac{{d}}{{t_w}} \leq 200 \epsilon_w = {limit_200_eps:.2f}\\\\')))
        req_check_eq.append(NoEscape(rf'2.&\text{{With 1st Longitudinal Stiffener: }}\\'))
        req_check_eq.append(NoEscape(rf'&\dfrac{{d}}{{t_w}} \leq 250 \epsilon_w = {limit_250_eps:.2f}\\\\'))    
        req_check_eq.append(NoEscape(rf'3.&\text{{With 2nd Longitudinal Stiffener: }}\\'))
        req_check_eq.append(NoEscape(rf'&\dfrac{{d}}{{t_w}} \leq 400 \epsilon_w = {limit_400_eps:.2f}\\\\'))
        req_check_eq.append(NoEscape(rf'4.&\text{{Actual Web Slenderness: }}\\\\'))
        req_check_eq.append(NoEscape(rf'&\dfrac{{d}}{{t_w}} = {d_tw_ratio:.2f}\\\\'))
        
        long_stiff_required = False
        second_stiff_required = False

        if d_tw_ratio <= limit_200_eps:
             req_check_eq.append(NoEscape(rf'&\text{{Since }} {d_tw_ratio:.2f} \leq {limit_200_eps:.2f}, \text{{ Limit Satsified.}}\\\\'))
             req_check_eq.append(NoEscape(r'&\text{Longitudinal Stiffeners NOT Required.}\\'))
             req_check_eq.append(NoEscape(r'\end{aligned}'))
             
             report_check.append([
                'Web Thickness Limits',
                '',
                req_check_eq,
                ''
            ])
             
             # Add placeholder rows for consistency
             report_check.append(['First Stiffener Placement', '', 'Not Required', ''])
             report_check.append(['First Stiffener - Moment of Inertia', '', 'Not Required', ''])
             report_check.append(['Second Stiffener (Neutral Axis)', '', 'Not Required', ''])

        else:
             long_stiff_required = True
             req_check_eq.append(NoEscape(rf'&\text{{Since }} {d_tw_ratio:.2f} > {limit_200_eps:.2f}, \text{{ Limit NOT Satsified.}}\\\\'))
             req_check_eq.append(NoEscape(r'&\text{Longitudinal Stiffeners REQUIRED.}\\\\'))
             req_check_eq.append(NoEscape(r'\end{aligned}'))
             
             report_check.append([
                'Web Thickness Limits',
                '',
                req_check_eq,
                ''
            ])

             # First Stiffener Placement
             y_comp = round((D - tf_top - tf_bot) / 5, 2)

             y_comp_eq = Math(inline=True)
             y_comp_eq.append(NoEscape(r'\begin{aligned}\\'))
             y_comp_eq.append(NoEscape(r'y &= \dfrac{1}{5}(D - t_f - t_f)\\\\'))
             y_comp_eq.append(NoEscape(rf'&= \dfrac{{1}}{{5}}({D:.1f} - {tf_top:.1f} - {tf_bot:.1f})\\\\'))
             y_comp_eq.append(NoEscape(rf'&= {y_comp:.2f} \text{{ mm}}\\\\'))
             y_comp_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.7.1.3]}\\'))
             y_comp_eq.append(NoEscape(r'\end{aligned}'))

             report_check.append([
                'First Stiffener Placement',
                'Distance from compression flange',
                y_comp_eq,
                ''
             ])

             # First Stiffener Design (Is_1 calculation)
             Is_1 = round(4 * c * (tw**3), 2)

             Is1_eq = Math(inline=True)
             Is1_eq.append(NoEscape(r'\begin{aligned}\\'))
             Is1_eq.append(NoEscape(r'I_s &\geq 4 c t_w^3\\\\'))
             Is1_eq.append(NoEscape(rf'&\geq 4 \times {c:.1f} \times ({tw:.1f})^3\\\\'))
             Is1_eq.append(NoEscape(rf'&\geq {Is_1:.2f} \text{{ mm}}^4\\\\'))
             Is1_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.7.2.4]}\\'))
             Is1_eq.append(NoEscape(r'\end{aligned}'))

             report_check.append([
                 'First Stiffener - Moment of Inertia',
                 '',
                 Is1_eq,
                 ''
             ])

             # Check for Second Stiffener Requirement
             Is2_check_eq = Math(inline=True)
             Is2_check_eq.append(NoEscape(r'\begin{aligned}\\'))
             Is2_check_eq.append(NoEscape(r'\text{Limit for single longitudinal stiffener:}\\\\'))
             Is2_check_eq.append(NoEscape(rf'\dfrac{{d}}{{t_w}} \leq 250 \epsilon_w = {limit_250_eps:.2f}\\\\'))
             Is2_check_eq.append(NoEscape(r'\text{Actual Web Slenderness:}\\\\'))
             Is2_check_eq.append(NoEscape(rf'\dfrac{{d}}{{t_w}} &= {d_tw_ratio:.2f}\\\\'))
             
             if d_tw_ratio > limit_250_eps:
                 second_stiff_required = True
                 Is2_check_eq.append(NoEscape(rf'\text{{Since }} {d_tw_ratio:.2f} > {limit_250_eps:.2f}, \text{{ Limit NOT Satsified.}}\\\\'))
                 Is2_check_eq.append(NoEscape(r'\text{Second Stiffener at N.A. REQUIRED.}\\'))
                 
                 # Add 2nd stiffener calculation to the same block or next
                 d_2 = round(D - tf_top - tf_bot, 2)
                 Is_2 = round(d_2 * (tw**3), 2)
                 Is2_check_eq.append(NoEscape(r'I_s &\geq d_2 \times t_w^3\\\\'))
                 Is2_check_eq.append(NoEscape(rf'&\geq {d_2:.2f} \times ({tw:.1f})^3\\\\'))
                 Is2_check_eq.append(NoEscape(rf'&\geq {Is_2:.2f} \text{{ mm}}^4\\\\'))
                 Is2_check_eq.append(NoEscape(r'&\text{[Ref: IS 800:2007, Cl.8.7.13.2, Eq. 1.42]}\\'))
                 Is2_check_eq.append(NoEscape(r'\end{aligned}'))
                 
                 report_check.append([
                    'Second Stiffener (Neutral Axis)',
                    '',
                    Is2_check_eq,
                    ''
                 ])
             else:
                 Is2_check_eq.append(NoEscape(rf'\text{{Since }} {d_tw_ratio:.2f} \leq {limit_250_eps:.2f}, \text{{ Limit Satsified.}}\\\\'))
                 Is2_check_eq.append(NoEscape(r'\text{NOT Required.}\\'))
                 Is2_check_eq.append(NoEscape(r'\end{aligned}'))
                 
                 report_check.append([
                    'Second Stiffener (Neutral Axis)',
                    '',
                    Is2_check_eq,
                    ''
                 ])


        # ==================== STIFFENER DESIGN SUMMARY ====================
        report_check.append(['SubSection', 'Stiffener Design Summary', table_format])

        # Get all stiffener parameters from pg_obj
        t_int_stiff = getattr(pg_obj, 'IntStiffThickness', 0)
        t_end_stiff = getattr(pg_obj, 'endstiffthickness', 0)
        
        # Determine Longitudinal Stiffener values based on requirement
        user_long_stiff = getattr(pg_obj, 'long_Stiffner', 'No') in ['Yes and 1 stiffener', 'Yes and 2 stiffeners']
        if long_stiff_required or user_long_stiff:
            t_long_stiff = getattr(pg_obj, 'longstiffener_thk', 'NA')
            num_long = getattr(pg_obj, 'longstiffener_no', 'Not Required')
            stiff_1_pos = getattr(pg_obj, 'x1', 'Not Required')
            stiff_2_pos = getattr(pg_obj, 'x2', 'Not Required')
        else:
            t_long_stiff = 'Not Required'
            num_long = 'Not Required'
            stiff_1_pos = 'Not Required'
            stiff_2_pos = 'Not Required'

        method_name = getattr(pg_obj, 'x', 'Simple Post Critical')
        int_spacing = getattr(pg_obj, 'c', 0)

        # Calculate number of end panel stiffeners
        if isinstance(t_end_stiff, (int, float)) and t_end_stiff > 0:
            num_end = "2 (Pair)"
        else:
            num_end = "0"

        summary_data = [
            ['Method', str(method_name)],
            ['End Panel Stiffener Thickness (mm)', f'{t_int_stiff:.1f}' if isinstance(t_int_stiff, (int, float)) else str(t_int_stiff)],
            ['Number of End Panel Stiffeners', num_end],
            ['Intermediate Stiffener Thickness (mm)', f'{t_int_stiff:.1f}' if isinstance(t_int_stiff, (int, float)) else str(t_int_stiff)],
            ['Intermediate Stiffener Spacing (mm)', f'{int_spacing:.1f}' if isinstance(int_spacing, (int, float)) else str(int_spacing)],
            ['Longitudinal Stiffener Thickness (mm)', f'{t_long_stiff:.1f}' if isinstance(t_long_stiff, (int, float)) else str(t_long_stiff)],
            ['Number of Longitudinal Stiffeners', str(num_long)],
            ['Stiffener 1 Pos. from Comp. Flange (mm)', f'{stiff_1_pos:.2f}' if isinstance(stiff_1_pos, (int, float)) else str(stiff_1_pos)],
            ['Stiffener 2 Pos. from Comp. Flange (mm)', f'{stiff_2_pos:.2f}' if isinstance(stiff_2_pos, (int, float)) else str(stiff_2_pos)]
        ]

        # Create formatted table
        for item in summary_data:
            param_name = item[0]
            param_value = item[1]
            
            summary_eq = Math(inline=True)
            summary_eq.append(NoEscape(r'\begin{aligned}\\'))
            summary_eq.append(NoEscape(rf'\text{{{param_value}}}'))
            summary_eq.append(NoEscape(r'\end{aligned}'))
            
            report_check.append([
                param_name,
                '',
                summary_eq,
                ''
            ])


        # ==================== OVERALL DESIGN CHECK ====================
        report_check.append(['SubSection', 'Overall Design Check', table_format])

        # READ utilization ratios from pg_obj
        ur_moment = round(getattr(pg_obj, 'moment_ratio', 0), 3)
        ur_shear = round(getattr(pg_obj, 'shear_ratio', 0), 3)
        ur_deflection = round(getattr(pg_obj, 'deflection_ratio', 0), 3)

        # Moment utilization - show calculation
        moment_ur_eq = Math(inline=True)
        moment_ur_eq.append(NoEscape(r'\begin{aligned}\\'))
        moment_ur_eq.append(NoEscape(r'UR_M &= \dfrac{M_{applied}}{M_d}\\'))
        if Md > 0:
            moment_ur_eq.append(NoEscape(rf'&= \dfrac{{{M_applied:.2f}}}{{{Md:.2f}}}\\\\'))
        moment_ur_eq.append(NoEscape(rf'&= {ur_moment:.3f}\\\\'))
        moment_ur_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            'Moment Utilization Ratio',
            moment_ur_eq,
            f'{ur_moment:.3f}',
            ''
        ])

        # Shear utilization - show calculation
        shear_ur_eq = Math(inline=True)
        shear_ur_eq.append(NoEscape(r'\begin{aligned}\\'))
        shear_ur_eq.append(NoEscape(r'UR_V &= \dfrac{V_{applied}}{V_d}\\\\'))
        if V_d > 0:
            shear_ur_eq.append(NoEscape(rf'&= \dfrac{{{V_applied:.2f}}}{{{V_d:.2f}}}\\\\'))
        shear_ur_eq.append(NoEscape(rf'&= {ur_shear:.3f}\\\\'))
        shear_ur_eq.append(NoEscape(r'\end{aligned}'))

        report_check.append([
            'Shear Utilization Ratio',
            shear_ur_eq,
            f'{ur_shear:.3f}',
            ''
        ])

        # Deflection utilization - show calculation if applicable
        if ur_deflection > 0:
            delta_actual_str = getattr(pg_obj, 'calculated_deflection', 'NA')
            if delta_actual_str not in ['NA', 'Skipped']:
                try:
                    delta_actual = round(float(delta_actual_str), 2)
                    delta_allow = round(L / defl_limit_ratio, 2)

                    defl_ur_eq = Math(inline=True)
                    defl_ur_eq.append(NoEscape(r'\begin{aligned}\\'))
                    defl_ur_eq.append(NoEscape(r'UR_{\delta} &= \dfrac{\delta_{actual}}{\delta_{allowable}}\\\\'))
                    if delta_allow > 0:
                        defl_ur_eq.append(NoEscape(rf'&= \dfrac{{{delta_actual:.2f}}}{{{delta_allow:.2f}}}\\\\'))
                    defl_ur_eq.append(NoEscape(rf'&= {ur_deflection:.3f}\\\\'))
                    defl_ur_eq.append(NoEscape(r'\end{aligned}'))

                    report_check.append([
                        'Deflection Utilization Ratio',
                        defl_ur_eq,
                        f'{ur_deflection:.3f}',
                        ''
                    ])
                except (ValueError, TypeError):
                    pass

        # Overall design status - calculate and display
        overall_ur = max(ur_moment, ur_shear, ur_deflection)

        overall_eq = Math(inline=True)
        overall_eq.append(NoEscape(r'\begin{aligned}\\'))
        overall_eq.append(NoEscape(r'UR_{overall} &= \max(UR_M, UR_V, UR_{\delta})\\\\'))
        overall_eq.append(NoEscape(rf'&= \max({ur_moment:.3f}, {ur_shear:.3f}, {ur_deflection:.3f})\\\\'))
        overall_eq.append(NoEscape(rf'&= {round(overall_ur, 3):.3f}\\'))
        overall_eq.append(NoEscape(r'\end{aligned}'))

        final_status = 'Pass' if design_status else 'Fail'

        ur_text = "< 1" if overall_ur < 1 else "> 1"
        report_check.append([
            'Overall Design Status',
            overall_eq,
            NoEscape(rf'{round(overall_ur, 3):.3f}\text{{ {ur_text}}}'),
            final_status
        ])

        logger.info("DDCL-compliant design checks prepared successfully")

    except Exception as e:
        logger.error(f"Error preparing stiffener/overall design-check sections: {str(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")

    # Guarantee a consistent report structure: the stiffener sections must always be
    # present. If an exception prevented either header from being appended, add it now
    # with an explanatory placeholder row instead of omitting the section entirely.
    existing_subsections = {row[1] for row in report_check
                            if len(row) >= 2 and row[0] == 'SubSection'}
    if 'Longitudinal Stiffener' not in existing_subsections:
        report_check.append(['SubSection', 'Longitudinal Stiffener', table_format])
        report_check.append(['Longitudinal Stiffener', '',
                             'Not evaluated for this design case (see design log)', ''])
    if 'Stiffener Design Summary' not in existing_subsections:
        report_check.append(['SubSection', 'Stiffener Design Summary', table_format])
        report_check.append(['Stiffener Design Summary', '',
                             'Not evaluated for this design case (see design log)', ''])

    return report_check