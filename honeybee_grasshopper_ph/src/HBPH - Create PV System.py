#
# Honeybee-PH: A Plugin for adding Passive-House data to LadybugTools Honeybee-Energy Models
# 
# This component is part of the PH-Tools toolkit <https://github.com/PH-Tools>.
# 
# Copyright (c) 2022, PH-Tools and bldgtyp, llc <phtools@bldgtyp.com> 
# Honeybee-PH is free software; you can redistribute it and/or modify 
# it under the terms of the GNU General Public License as published 
# by the Free Software Foundation; either version 3 of the License, 
# or (at your option) any later version. 
# 
# Honeybee-PH is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of 
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the 
# GNU General Public License for more details.
# 
# For a copy of the GNU General Public License
# see <https://github.com/PH-Tools/honeybee_ph/blob/main/LICENSE>.
# 
# @license GPL-3.0+ <http://spdx.org/licenses/GPL-3.0+>
#
"""
Create HBPH Photovoltaic Energy System.
-
NOTE: Using the component will add ONLY the Passive House devices and will **NOT** add 
any components to the HB-Energy model. If you need to model mechancial equipment for an EnergyPlus
/ OpenStudio simulation then you must also use the Honeybee-Energy / IronBug components to setup
those devices separate from the inputs defined on the component here.
-
EM December 29, 2026
    Args:
        _display_name: (str): The display name for the PV-System.
        
        _annual_kWh: (float) The total annual PV System yield in kWh
        
        _array_size: (float) Optional. The total capacity of the PV Array, in kW.
        
        _utilization_factor: (float) 0.0-1.0. The part of the yield which is used on-site. Not used
            with the PV utilization calculator, which finds it.
        
        location_: (str) Optional. Where the array is. Input either -
            1-On-Site
            2-Off-Site
        
        onsite_utilization_: (str) Optional. How the utilization of an on-site array is found. Input either -
            1-User Defined (uses the _utilization_factor)
            2-PV Utilization Calculator
            If nothing is connected, the METr export uses 1 and the WUFI-Passive export uses 2.
        
        offsite_utilization_: (str) Optional. The kind of off-site array. Input either -
            1-Directly Owned
            2-Community
            3-Virtual Power Purchase Agreement
            4-RECs
        
    Returns:
        pv_system_: The new HBPH PV System which can be added to one or more
            Honeybee-Rooms using the "HBPH - Add Renewable Energy Devices" component.
"""

import scriptcontext as sc
import Rhino as rh
import rhinoscriptsyntax as rs
import ghpythonlib.components as ghc
import Grasshopper as gh


try:
    from honeybee_ph_utils import preview
except ImportError as e:
    raise ImportError('\nFailed to import honeybee_ph_utils:\n\t{}'.format(e))

try:
    from honeybee_ph_rhino import gh_compo_io, gh_io
except ImportError as e:
    raise ImportError('\nFailed to import honeybee_ph_rhino:\n\t{}'.format(e))


#-------------------------------------------------------------------------------
import honeybee_ph_rhino._component_info_
reload(honeybee_ph_rhino._component_info_)
ghenv.Component.Name = "HBPH - Create PV System"
DEV = honeybee_ph_rhino._component_info_.set_component_params(ghenv, dev=False)
if DEV:
    reload(gh_io)
    from honeybee_ph_rhino.gh_compo_io.hvac import create_pv_system as gh_compo_io
    reload(gh_compo_io)
    

# ------------------------------------------------------------------------------
# -- GH Interface
IGH = gh_io.IGH( ghdoc, ghenv, sc, rh, rs, ghc, gh )


#-------------------------------------------------------------------------------
# -- Create the new PV System
gh_compo_interface = gh_compo_io.GHCompo_CreatePVDevice(
        IGH,
        _display_name,
        _annual_kWh,
        _array_size,
        _utilization_factor,
        location_,
        onsite_utilization_,
        offsite_utilization_,
    )
pv_system_ = gh_compo_interface.run()

# -------------------------------------------------------------------------------------
preview.object_preview(pv_system_)