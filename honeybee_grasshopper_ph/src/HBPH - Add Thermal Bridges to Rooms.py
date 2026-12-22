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
Add new PH Thermal Bridge objects to one or more Honeybee Rooms. Each HB Room holds its own set of 
Thermal Bridges, shared with every HB Room that received the same ones. The 'Bldg Segment' component 
gathers the Thermal Bridges of all its HB Rooms and gives every HB Room in the segment all of them: 
use this component before 'Bldg Segment' to add Thermal Bridges to the whole segment. After 'Bldg Segment', 
the Thermal Bridges are added only to the HB Rooms input here. Each certified Building Segment counts the 
Thermal Bridges of its own HB Rooms once. One assigned to HB Rooms in two certified Building Segments counts in both.
-
EM December 22, 2026

    Args:
        _thermal_bridges: (List[PhThermalBridge]) A list of the new PH Thermal Bridge
            objects to add to the Honeybee Rooms.
            
        _hb_rooms: (List[room.Room]) The Honeybee Rooms to have the 
            thermal bridges added. 
            
    Returns:
        hb_rooms_: (List[room.Room]) The Honeybee-Rooms with the new Thermal Bridges
            added.
"""

try:
    from honeybee_ph_rhino import gh_compo_io, gh_io
except ImportError as e:
    raise ImportError('\nFailed to import honeybee_ph_rhino:\n\t{}'.format(e))

#-------------------------------------------------------------------------------
import honeybee_ph_rhino._component_info_
reload(honeybee_ph_rhino._component_info_)
ghenv.Component.Name = "HBPH - Add Thermal Bridges to Rooms"
DEV = True
honeybee_ph_rhino._component_info_.set_component_params(ghenv)
DEV = honeybee_ph_rhino._component_info_.set_component_params(ghenv, dev=False)
if DEV:
    reload(gh_compo_io)
    reload(gh_io)


#-------------------------------------------------------------------------------
gh_compo_interface = gh_compo_io.GHCompo_AddTBs(
        _hb_rooms,
        _thermal_bridges
    )
hb_rooms_ = gh_compo_interface.run()