# -- First: a clear message in every component if the honeybee-ph library is still 1.x.
from honeybee_ph_rhino._library_version import check_honeybee_ph_version  # isort: split

check_honeybee_ph_version()

# -- Import all the interfaces to simplify the API within Grasshopper
# -- Assemblies
# -- Window Constructions
from honeybee_ph_rhino.gh_compo_io.addnl_zone import GHCompo_AdditionalZone
from honeybee_ph_rhino.gh_compo_io.apertures import *
from honeybee_ph_rhino.gh_compo_io.assmbly_create_air_layer_mat import GHCompo_AirLayerMaterial
from honeybee_ph_rhino.gh_compo_io.assmbly_create_detailed_const import GHCompo_CreateDetailedConstructions
from honeybee_ph_rhino.gh_compo_io.assmbly_create_heterogeneous_material import GHCompo_CreateHeterogeneousMaterial

# -- Envelope
from honeybee_ph_rhino.gh_compo_io.assmbly_create_sd_const import GHCompo_CreateSDConstructions
from honeybee_ph_rhino.gh_compo_io.assmbly_create_wood_framing_material import GHCompo_CreateWoodFramingMaterial
from honeybee_ph_rhino.gh_compo_io.assmbly_set_mat_color import GHCompo_SetMaterialColor
from honeybee_ph_rhino.gh_compo_io.assmbly_set_material_column_and_row import GHCompo_SetMaterialColumnAndRow
from honeybee_ph_rhino.gh_compo_io.building_create_team_member import GHCompo_CreateProjectTeamMember

# -- Building Segment
from honeybee_ph_rhino.gh_compo_io.building_segment import GHCompo_BuildingSegment
from honeybee_ph_rhino.gh_compo_io.building_set_project_data import GHCompo_SetProjectData
from honeybee_ph_rhino.gh_compo_io.cert import *

# -- Climate
from honeybee_ph_rhino.gh_compo_io.climate_conver_fact import GHCompo_ConversionFactor
from honeybee_ph_rhino.gh_compo_io.climate_data import GHCompo_ClimateData
from honeybee_ph_rhino.gh_compo_io.climate_location import GHCompo_Location
from honeybee_ph_rhino.gh_compo_io.climate_monthly_radiation import GHCompo_CreateMonthlyRadiation
from honeybee_ph_rhino.gh_compo_io.climate_monthly_temps import GHCompo_MonthlyTemps
from honeybee_ph_rhino.gh_compo_io.climate_peak_load import GHCompo_CreatePeakLoad
from honeybee_ph_rhino.gh_compo_io.climate_PHPP_code import GHCompo_PHPPCodes
from honeybee_ph_rhino.gh_compo_io.climate_site import GHCompo_Site
from honeybee_ph_rhino.gh_compo_io.climate_site_from_phius_file import GHCompo_CreateSiteFromPhiusFile

# -- Foundations
from honeybee_ph_rhino.gh_compo_io.foundations_add import GHCompo_AddFoundations
from honeybee_ph_rhino.gh_compo_io.foundations_create import GHCompo_CreateFoundations
from honeybee_ph_rhino.gh_compo_io.hvac import *

# -- OpenPH
from honeybee_ph_rhino.gh_compo_io.openph import *

# -- Organize
from honeybee_ph_rhino.gh_compo_io.organize_spaces import GHCompo_OrganizeSpaces
from honeybee_ph_rhino.gh_compo_io.program import *
from honeybee_ph_rhino.gh_compo_io.set_spec_heat_cap import GHCompo_SetRoomSpecHeatCaps
from honeybee_ph_rhino.gh_compo_io.shading import *
from honeybee_ph_rhino.gh_compo_io.shw import *

# -- Interior Spaces
from honeybee_ph_rhino.gh_compo_io.space_add_spc import GHCompo_AddPHSpaces
from honeybee_ph_rhino.gh_compo_io.space_create_from_hb_rooms import GHCompo_CreatePHSpacesFromHBRooms
from honeybee_ph_rhino.gh_compo_io.space_create_spc import GHCompo_CreatePHSpaces
from honeybee_ph_rhino.gh_compo_io.space_create_vent_rates import GHCompo_CreateSpaceVent
from honeybee_ph_rhino.gh_compo_io.space_get_flr_seg_data import GHCompo_GetFloorSegData
from honeybee_ph_rhino.gh_compo_io.summer_ventilation import *

# -- Thermal Bridges
from honeybee_ph_rhino.gh_compo_io.tb_add import GHCompo_AddTBs
from honeybee_ph_rhino.gh_compo_io.tb_create import GHCompo_CreateTB

# -- Visualize
from honeybee_ph_rhino.gh_compo_io.visualize_spaces import GHCompo_VisualizeSpaces
from honeybee_ph_rhino.gh_compo_io.visualize_win_frames import GHCompo_VisualizeWindowFrameElements
from honeybee_ph_rhino.gh_compo_io.write_metr_json import GHCompo_WriteMetrJson
from honeybee_ph_rhino.gh_compo_io.write_PHPP import GHCompo_WriteToPHPP
from honeybee_ph_rhino.gh_compo_io.write_ppp import GHCompo_WritePPPFile

# -- Export
from honeybee_ph_rhino.gh_compo_io.write_wufi_xml_settings import GHCompo_WriteWufiXmlSettings
from honeybee_ph_rhino.gh_compo_io.write_wuif_xml import GHCompo_WriteWufiXml
