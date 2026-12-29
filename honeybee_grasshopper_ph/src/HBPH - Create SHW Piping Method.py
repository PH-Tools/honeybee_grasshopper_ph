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
Set the method used to calculate the hot water piping losses, and that method's inputs.
Connect the result to the 'piping_method_' input of the 'HBPH - Create SHW System' component.
Use this to set the type of hot water fixtures (standard or low-flow) for a Phius project.
-
Phius certification uses method 3 for residential projects and method 1 for non-residential.
METr only has methods 1 and 3: methods 2 and 4 are written to METr as method 3.
-
EM December 28, 2026

    Args:
        
        _method: [str] The calculation method. The other inputs change to match it. Input either -
"1-Simplified individual pipes"
"2-Simplified hot water piping calculator"
"3-Hot water piping calculator (unit method)"
"4-Hot water piping calculator (floor method)"
    
    Returns:
        piping_method_: [PhHwPipingMethod] The piping calculation method, for the 'HBPH - Create 
            SHW System' component.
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
ghenv.Component.Name = "HBPH - Create SHW Piping Method"
DEV = honeybee_ph_rhino._component_info_.set_component_params(ghenv, dev=False)
if DEV:
    reload(gh_io)
    reload(gh_compo_io)


# ------------------------------------------------------------------------------
# -- GH Interface
IGH = gh_io.IGH( ghdoc, ghenv, sc, rh, rs, ghc, gh )


#-------------------------------------------------------------------------------
# -- Setup the input nodes, get all the user input values
input_dict = gh_compo_io.shw.create_piping_method.get_component_inputs(_method)
gh_io.setup_component_inputs(IGH, input_dict)
input_values_dict = gh_io.get_component_input_values(ghenv)


#-------------------------------------------------------------------------------
# -- Build the piping method
gh_compo_interface = gh_compo_io.GHCompo_CreateSHWPipingMethod(
        IGH,
        _method,
        input_values_dict,
    )
piping_method_ = gh_compo_interface.run()


#-------------------------------------------------------------------------------
# -- Preview
preview.object_preview(piping_method_)