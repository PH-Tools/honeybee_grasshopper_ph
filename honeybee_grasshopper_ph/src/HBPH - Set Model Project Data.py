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
Set project-level team contact and metadata on a Honeybee-PH Model. Any inputs left
unconnected preserve the existing values already stored on the Model's ProjectTeam.
-
EM Dec 20, 2026

    Args:
        _customer: (Optional[ProjectTeamMember]) Customer / client contact info.
        _building: (Optional[ProjectTeamMember]) Building contact / address info.
        _owner: (Optional[ProjectTeamMember]) Building owner contact info.
        _designer: (Optional[ProjectTeamMember]) Project designer / architect info.
        _model: (Model) The Honeybee Model to update.
        project_name_: (Optional[str]) Project name exported to METr (pN). Leave blank
            to keep any existing project name on the model; pass an empty string to clear.
        year_constructed_: (Optional[int]) Year of construction exported to WUFI-Passive
            (Year_Construction) and METr (bYCon). Use 0 when unknown; leave blank to keep
            any existing value on the model.
        owner_is_client_: (Optional[bool]) Set True if the owner is also the client;
            exported to WUFI-Passive (OwnerIsClient) and METr (oIsC). Leave blank to keep
            any existing value on the model.
            
    Returns:
        model_: The updated Honeybee Model with project data applied.
"""

import scriptcontext as sc
import Rhino as rh
import rhinoscriptsyntax as rs
import ghpythonlib.components as ghc
import Grasshopper as gh

try:
    from honeybee_ph_rhino import gh_io, gh_compo_io
except ImportError as e:
    raise ImportError('\nFailed to import honeybee_ph_rhino:\n\t{}'.format(e))

try:
    from honeybee_ph_utils import preview
except ImportError as e:
    raise ImportError('\nFailed to import honeybee_ph_utils:\n\t{}'.format(e))
    
#-------------------------------------------------------------------------------
import honeybee_ph_rhino._component_info_
reload(honeybee_ph_rhino._component_info_)
ghenv.Component.Name = "HBPH - Set Model Project Data"
DEV = honeybee_ph_rhino._component_info_.set_component_params(ghenv, dev=False)
if DEV:
    from honeybee_ph_rhino.gh_compo_io import building_set_project_data as gh_compo_io
    reload(gh_compo_io)
    reload(gh_io)

# ------------------------------------------------------------------------------
# -- GH Interface
IGH = gh_io.IGH( ghdoc, ghenv, sc, rh, rs, ghc, gh )

#-------------------------------------------------------------------------------
gh_compo_interface = gh_compo_io.GHCompo_SetProjectData(
        IGH,
        _customer,
        _building, 
        _owner,
        _designer,
        _model,
        project_name_,
        year_constructed_,
        owner_is_client_,
    )
model_ = gh_compo_interface.run()
    
#-------------------------------------------------------------------------------
# -- Preview
if model_:
    preview.object_preview(model_.properties.ph.team)