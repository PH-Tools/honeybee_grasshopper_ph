# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""Grasshopper Interface Class. Used to pass Rhino, GH side dependencies to all other classes.

This is done so that other classes can be tested by mocking out this Interface. If I
could figure out how to get Rhino dependencies to be recognized by testing framework,
probably would not need something like this? I suppose it does help reduce coupling?
"""

import re
from contextlib import contextmanager
from copy import deepcopy
from hashlib import md5

try:
    from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
except ImportError:
    pass  # Python 3

try:
    from itertools import izip as zip  # type: ignore
except ImportError:
    pass  # Python3+

try:
    import System  # type: ignore
    from System import Object  # type: ignore
except ImportError:
    raise ImportError("Failed to import System")

try:
    from GhPython import Component
except ImportError:
    raise ImportError("Failed to import GhPython")

try:
    import Grasshopper
except ImportError:
    raise ImportError("Failed to import Grasshopper")

try:
    import Rhino
except ImportError:
    raise ImportError("Failed to import Rhino")

try:
    import honeybee.face
except ImportError:
    raise ImportError("Failed to import honeybee")

try:
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_rhino.fromgeometry import from_face3d, from_linesegment3d, from_mesh3d, from_point3d, from_polyline3d
    from ladybug_rhino.togeometry import to_face3d, to_linesegment3d, to_mesh3d, to_point3d, to_polyline3d
except ImportError:
    raise ImportError("Failed to import ladybug_geometry")

try:
    from honeybee_ph_utils.input_tools import clean_get, input_to_int
except ImportError:
    raise ImportError("Failed to import honeybee_ph_utils")


class LBTGeometryConversionError(Exception):
    def __init__(self, _in):
        self.message = 'Input Error: Cannot convert "{}" to LBT Geometry.'.format(type(_in))

        super(LBTGeometryConversionError, self).__init__(self.message)


class IGH:
    """PyPH Interface for basic Grasshopper (and Rhino) dependencies that can be
        used by other classes which accept this Interface object.

    Arguments:
    ----------
        * _ghdoc: (ghdoc)
        * _ghenv: (ghenv)
        * _sc: (scriptcontext)
        * _rh: (Rhino)
        * _rs (rhinoscriptsyntax)
        * _ghc (ghpythonlib.components)
        * _gh (Grasshopper)
    """

    def __init__(self, _ghdoc, _ghenv, _sc, _rh, _rs, _ghc, _gh):
        # type: (Any, Any, Any, Rhino, Any, Any, Grasshopper) -> None
        self.ghdoc = _ghdoc
        self.ghenv = _ghenv
        self.scriptcontext = _sc
        self.Rhino = _rh
        self.rhinoscriptsyntax = _rs
        self.ghpythonlib_components = _ghc
        self.Grasshopper = _gh

    @property
    def rs(self):
        """Convenience Attribute Alias."""
        return self.rhinoscriptsyntax

    @property
    def ghc(self):
        """Convenience Attribute Alias."""
        return self.ghpythonlib_components

    @property
    def sc(self):
        """Convenience Attribute Alias."""
        return self.scriptcontext

    def DataTree(self, _type=Object):
        # type: (Any) -> Any
        """Facade for Grasshopper.DataTree[_type]"""
        return self.Grasshopper.DataTree[_type]()  # type: ignore

    def GH_Path(self, _i):
        # type: (int) -> Any
        """Facade for Grasshopper.Kernel.Data.GH_Path"""
        return self.Grasshopper.Kernel.Data.GH_Path(_i)

    def gh_compo_find_input_index_by_name(self, _input_name):
        # type: (str) -> int
        """
        Compares an input name against the list of GH_Component Inputs. Returns the
        index of any match or None if not found

        Arguments:
        ----------
            * _input_name (str): The name to search for

        Returns:
        --------
            * (int): The index of the matching item
        """

        for i, each in enumerate(list(self.ghenv.Component.Params.Input)):
            names = [str(each.Name).upper(), str(each.NickName).upper()]
            if _input_name.upper() in names:
                return i

        raise Exception('Error: The input node "{}" cannot be found?'.format(_input_name))

    def gh_compo_get_input_for_node_number(self, _node_number):
        # type: (int) -> GH_Structure[IGH_Goo]
        """Returns the 'VolatileData' for a GH-Component's Input Param.

        Arguments:
        ----------
            * _node_number (int): The number of the GH-Component Input Node to read.

        Returns:
        --------
            * (GH_Structure[IGH_Goo]): The 'VolatileData' of the GH-Component Input Node.
        """
        return self.ghenv.Component.Params.Input[_node_number].VolatileData

    def gh_compo_get_input_guids(self, _input_index_number, _branch_num=0):
        # type: (int, int) -> List[System.Guid]
        """
        Returns a list of all the GUIDs of the objects being passed to the
        component's specified input node.

        Arguments:
        ----------
            * _input_index_number (int): The index number of the input node to
                look at.

        Returns:
        --------
            * list[System.Guid]: The GUIDs of the objects being input into the specified
                component input node.
        """

        guids = []
        try:
            for _ in self.ghenv.Component.Params.Input[_input_index_number].VolatileData[_branch_num]:
                try:
                    guids.append(_.ReferenceID)
                except AttributeError:
                    # If input doesn't have a ReferenceID, its probably a Panel text or number input
                    guids.append(None)
        except ValueError:
            nm = self.ghenv.Component.Params.Input[_input_index_number].NickName
            print('No input values found for "{}".'.format(nm))

        return guids

    @contextmanager
    def context_rh_doc(self):
        """
        Context Manager used to switch Grasshopper's scriptcontext.doc
        to Rhino.RhinoDoc.ActiveDoc temporarily. This is needed when trying
        to access information such as UserText for Rhino objects

        Use:
        ----
        >>> with context_rh_doc():\n
        >>>    run_some_command( gh_component_input )
        """

        try:
            self.scriptcontext.doc = self.Rhino.RhinoDoc.ActiveDoc
            yield
        except Exception as e:
            self.scriptcontext.doc = self.ghdoc
            print("Exception:", e.message)
            raise Exception
        finally:
            self.scriptcontext.doc = self.ghdoc

    def get_rh_obj_UserText_dict(self, _rh_obj_guids):
        # type: (System.guid) -> List[Dict]
        """
        Get any Rhino-side UserText attribute data for the Object/Elements.
        Note: this only works in Rhino v6.0+ I believe...

        Arguments:
        ----------
            _rh_obj_guids (list[Rhino Guid]): The Rhino Guid(s) of the Object/Elements.

        Returns:
        --------
            output_list (list[dict]): A list of dictionaries, each with all the data found
                in the Rhino object's UserText library.
        """

        def is_grasshopper_geometry(_guid):
            """If its GH generated geom, will have this GUID always"""
            return str(_guid) == "00000000-0000-0000-0000-000000000000"

        if not _rh_obj_guids:
            return []
        if not isinstance(_rh_obj_guids, list):
            _rh_obj_guids = [_rh_obj_guids]

        output_list = []
        with self.context_rh_doc():
            for guid in _rh_obj_guids:
                if not guid or is_grasshopper_geometry(guid):
                    output_list.append({"Object Name": None})
                else:
                    # -- Go get the data from Rhino
                    rh_obj = self.Rhino.RhinoDoc.ActiveDoc.Objects.Find(guid)
                    object_rh_UserText_dict = {
                        k: self.rhinoscriptsyntax.GetUserText(rh_obj, k)
                        for k in self.rhinoscriptsyntax.GetUserText(rh_obj)
                    }

                    # -- Fix the name
                    object_name = self.rhinoscriptsyntax.ObjectName(guid)
                    object_rh_UserText_dict["Object Name"] = object_name

                    output_list.append(object_rh_UserText_dict)

        return output_list

    def convert_to_LBT_geom(self, _inputs):
        # type: (List[Any]) -> List[List]
        """Converts a list of RH- or GH-Geometry into a list of LBT-Geometry. If
            input is a string, boolean or number, will just return that without converting.

            Note: The return is a list of lists since the lbt converter might return
            triangulated faces in some cases.

        Arguments:
        ----------
            * _inputs (list[Any]): The Rhino items / objects to try and convert

        Returns:
        --------
            * list[list]: The input (RH/GH) geometry, converted to LBT-Geometry
        """

        if not isinstance(_inputs, list):
            _inputs = [_inputs]
        lbt_geometry = []
        for i, _ in enumerate(_inputs):
            if isinstance(_, list):
                for __ in _:
                    result = self.convert_to_LBT_geom(__)
                    lbt_geometry.append(result)
            elif isinstance(_, (str, int, float)):
                try:
                    lbt_geometry.append(float(str(_)))
                except ValueError:
                    lbt_geometry.append(str(_))
            elif isinstance(_, bool):
                lbt_geometry.append(_)
            elif isinstance(_, self.Rhino.Geometry.Brep):
                lbt_geometry.append(to_face3d(_))
            elif isinstance(_, self.Rhino.Geometry.PolylineCurve):
                lbt_geometry.append(to_polyline3d(_))
            elif isinstance(_, self.Rhino.Geometry.LineCurve):
                lbt_geometry.append(to_linesegment3d(_))
            elif isinstance(_, self.Rhino.Geometry.Line):
                lbt_geometry.append(to_linesegment3d(self.Rhino.Geometry.LineCurve(_)))
            elif isinstance(_, self.Rhino.Geometry.Mesh):
                lbt_geometry.append(to_mesh3d(_))
            elif isinstance(_, self.Rhino.Geometry.Point3d):
                lbt_geometry.append(to_point3d(_))
            else:
                raise LBTGeometryConversionError(_)

        return lbt_geometry

    def convert_to_rhino_geom(self, _inputs):
        # type: (List) -> List
        """Converts a list of LBT-Geometry into RH-Geometry.

        Arguments:
        ----------
            * _inputs (List): The LBT Geometry items / objects to try and convert

        Returns:
        --------
            * list: The input LBT geometry, converted to Rhino-Geometry
        """

        if not isinstance(_inputs, list):
            _inputs = [_inputs]

        rh_geom = []
        for _ in _inputs:
            if isinstance(_, list):
                for __ in _:
                    result = self.convert_to_rhino_geom(__)
                    rh_geom.append(result)
            elif isinstance(_, honeybee.face.Face):
                rh_geom.append(from_face3d(_.geometry))
            elif isinstance(_, honeybee.face.Face3D):
                rh_geom.append(from_face3d(_))
            else:
                raise Exception('Input Error: Cannot convert "{}" to Rhino Geometry.'.format(type(_)))

        return rh_geom

    def inset_LBT_face(self, _lbt_face, _inset_distance):
        # type: (honeybee.face.Face, float) -> List
        """Converts an LBT face to Rhino Geom and performs an 'inset' operation on it. Returns the newly inset Face3D

        Arguments:
        ----------
            * _lbt_face (honeybee.face.Face): The LBT Face to inset
            * _inset_distance (float): The distance to inset the surface

        Returns:
        --------
            * (List): A new LBT Face, inset by the specified amount
        """

        rh_floor_surface = self.convert_to_rhino_geom(_lbt_face)

        if _inset_distance < 0.001:
            return rh_floor_surface

        # -----------------------------------------------------------------------
        srfcPerim = self.ghpythonlib_components.JoinCurves(
            self.ghpythonlib_components.BrepEdges(rh_floor_surface)[0], preserve=False
        )

        # Get the inset Curve
        # -----------------------------------------------------------------------
        srfcCentroid = self.Rhino.Geometry.AreaMassProperties.Compute(rh_floor_surface).Centroid
        plane = self.ghpythonlib_components.XYPlane(srfcCentroid)
        plane = self.ghpythonlib_components.IsPlanar(rh_floor_surface, True).plane
        srfcPerim_Inset_Pos = self.ghpythonlib_components.OffsetCurve(srfcPerim, _inset_distance, plane, 1)
        srfcPerim_Inset_Neg = self.ghpythonlib_components.OffsetCurve(srfcPerim, _inset_distance * -1, plane, 1)

        # Choose the right Offset Curve. The one with the smaller area
        # Check IsPlanar first to avoid self.grasshopper_components.BoundarySurfaces error
        # -----------------------------------------------------------------------
        if srfcPerim_Inset_Pos.IsPlanar:
            srfcInset_Pos = self.ghpythonlib_components.BoundarySurfaces(srfcPerim_Inset_Pos)
        else:
            srfcInset_Pos = self.ghpythonlib_components.BoundarySurfaces(srfcPerim)  # Use the normal perim

        if srfcPerim_Inset_Neg.IsPlanar():
            srfcInset_Neg = self.ghpythonlib_components.BoundarySurfaces(srfcPerim_Inset_Neg)
        else:
            srfcInset_Neg = self.ghpythonlib_components.BoundarySurfaces(srfcPerim)  # Use the normal perim

        # -----------------------------------------------------------------------
        area_Pos = self.ghpythonlib_components.Area(srfcInset_Pos).area
        area_neg = self.ghpythonlib_components.Area(srfcInset_Neg).area

        if area_Pos < area_neg:
            return self.convert_to_LBT_geom(srfcInset_Pos)
        else:
            return self.convert_to_LBT_geom(srfcInset_Neg)

    def merge_Face3D(self, _face3Ds):
        # type: (List[honeybee.face.Face3D]) -> List[List[honeybee.face.Face3D] ]
        """Combine a set of Face3D surfaces together into 'merged' Face3Ds

        This *should* work on surfaces that are touching, AND ones that overlap. Using
        GH MergeFaces() only works on 'touching' surfaces, but not overlapping ones.
        Using 'RegionUnion' should work on both touching and overlapping surfaces.

        Arguments:
        ----------
            * _face3Ds (list[honeybee.face.Face3D]): The Face3Ds to try and merge

        Returns:
        --------
            * (list[list[honeybee.face.Face3D]]): The merged Face3Ds
        """

        # -- Pull out the Perimeter curves from each Face3D
        perims = []
        for face3D in _face3Ds:
            rh_brep = self.convert_to_rhino_geom(face3D)
            faces, edges, vertices = self.ghpythonlib_components.DeconstructBrep(rh_brep)
            perims.append(self.ghpythonlib_components.JoinCurves(edges, True))

        joined_curves = self.ghpythonlib_components.RegionUnion(perims)

        if not isinstance(joined_curves, list):
            joined_curves = [joined_curves]

        # -- Intersect and Merge the Perimeter Curves back together, make new Face3Ds
        new_LBT_face3ds = []
        for crv in joined_curves:
            merged_breps = self.Rhino.Geometry.Brep.CreatePlanarBreps(crv, 0.01)

            for new_brep in merged_breps:
                new_LBT_Face = self.convert_to_LBT_geom(new_brep)
                new_LBT_face3ds.extend(new_LBT_Face)

        return new_LBT_face3ds

    def extrude_Face3D_WorldZ(self, _face3D, _dist=2.5):
        # type: (List[Face3D], float) -> List[Face3D]
        """Returns a list of Face3D surfaces representing a closed brep extrusion of the base Face3D"""
        extrusion_vector = self.ghpythonlib_components.UnitZ(_dist)
        rh_brep = from_face3d(_face3D)
        volume_geom = self.ghpythonlib_components.Extrude(rh_brep, extrusion_vector)
        try:
            volume_geom = volume_geom.ToBrep()
        except AttributeError:
            pass

        return self.convert_to_LBT_geom(volume_geom)[0]

    def component_solve_key(self):
        # type: () -> str
        """Name this iteration of the running component: open document, component instance and iteration.

        The same component gives the same key on every solve while its document stays
        open, so values derived from it stay stable across recomputes.
        """
        component = self.ghenv.Component
        document = component.OnPingDocument()
        runtime_id = document.RuntimeID if document else ""
        return "{}:{}:{}".format(runtime_id, component.InstanceGuid, component.RunCount)

    def error(self, _in):
        """Raise a runtime Error message on the GH Component"""
        if not _in:
            return None
        else:
            level = self.Grasshopper.Kernel.GH_RuntimeMessageLevel.Error
            self.ghenv.Component.AddRuntimeMessage(level, _in)

    def warning(self, _in):
        """Raise a runtime Warning message on the GH Component"""
        if not _in:
            return None
        else:
            level = self.Grasshopper.Kernel.GH_RuntimeMessageLevel.Warning
            self.ghenv.Component.AddRuntimeMessage(level, _in)

    def remark(self, _in):
        """Raise a runtime Note message on the GH Component"""
        if not _in:
            return None
        else:
            level = self.Grasshopper.Kernel.GH_RuntimeMessageLevel.Remark
            self.ghenv.Component.AddRuntimeMessage(level, _in)

    def get_rhino_unit_system_name(self):
        # type: () -> str
        """Returns the Rhino Unit System Name as a string."""
        return str(self.sc.doc.ModelUnitSystem)

    def duplicate_data_to_branches(self, _data, _branch_count=1, _shallow=True):
        # type: (List[Any], int, bool) -> DataTree[Object]
        """Duplicate a list of data into a DataTree with the specified number of branches.

        Arguments:
        ----------
            * data: (Iterable[Any]) The data that you would like to duplicate onto the new branches.
            * branch_count: (int) The number of branches that you would like to create.
            * shallow: (bool) default=True. If set to True, the data will be 'shallow' copied onto the new branches.

        Returns:
        --------
            * DataTree[Object]: A DataTree with data copied onto the specified number of branches.
        """
        output_tree_ = self.DataTree()
        if _shallow == True:
            for i in range(_branch_count):
                output_tree_.AddRange(_data, self.GH_Path(i))
        else:
            for i in range(_branch_count):
                output_tree_.AddRange(deepcopy(_data), self.GH_Path(i))

        return output_tree_

    @property
    def tolerance(self):
        # type: () -> float
        return self.scriptcontext.doc.ModelAbsoluteTolerance


class ComponentInput:
    """GH-Component Input Node data class."""

    def __init__(
        self,
        _name="-",
        _description="",
        _access=0,
        _type_hint=Component.NoChangeHint(),
        _target_unit=None,
        _nickname=None,
        _former_names=(),
        _meaning=None,
    ):
        # type: (str, str, int, Component.NoChangeHint, Optional[str], Optional[str], Sequence[str], Optional[str]) -> None
        self.name = _name
        self.description = _description
        self.access = _access  # 0='item, 1='list', 2='tree'
        self.type_hint = _type_hint
        self.target_unit = _target_unit
        self.nickname = _nickname  # Canvas label; 'name' stays the value-lookup key
        self.former_names = _former_names  # Labels in older versions, so that saved files keep their connections
        # -- What a value means, if that changes with the type while the name stays: 'wood boiler' for a 'fuel' code.
        # -- Give one to the input of every type, or to none: a connection without a meaning is from an older file, and
        # -- is used for any. Saved files hold this text. To change it, add '<name> (<old meaning>)' to the 'former_names'.
        if _meaning and re.search(r"[\[\];\n]", _meaning):
            raise ValueError("The meaning '{}' of '{}' cannot contain [ ] ; or a new line.".format(_meaning, _name))
        self.meaning = _meaning

    def __str__(self):
        return "{}(name={})".format(
            self.__class__.__name__,
            self.name,
        )

    def __repr__(self):
        return str(self)

    def ToString(self):
        return str(self)


def handle_inputs(IGH, _input_objects, _input_name, _branch_num=0):
    # type: (IGH, list, str, int) -> List[dict]
    """
    Generic Rhino / GH Geometry input handler

    Arguments:
    ----------
        * IGH (PyPH_Rhino.gh_io.IGH)
        * _input_objects (Any):
        * _input_name (str):

    Returns:
    --------
        (list[dict]): A list of the object dictionaries with all the information found.
    """

    if not isinstance(_input_objects, list):
        _input_objects = list(_input_objects)

    # -- Get the Input Object Attribute UserText values (if any)
    input_index_number = IGH.gh_compo_find_input_index_by_name(_input_name)
    input_guids = IGH.gh_compo_get_input_guids(input_index_number, _branch_num)
    inputs = IGH.get_rh_obj_UserText_dict(input_guids)

    # -- Add the Input Geometry to the output dictionary
    input_geometry_lists = IGH.convert_to_LBT_geom(_input_objects)

    output_list = []
    for input_dict, geometry_list in zip(inputs, input_geometry_lists):
        if not isinstance(geometry_list, list):
            geometry_list = [geometry_list]

        for geometry in geometry_list:
            item = deepcopy(input_dict)
            item.update({"Geometry": [geometry]})
            output_list.append(item)

    return output_list


# ---------------------------------------------------------------------------------------------------------------------
# -- When the type changes, a node can become a different input while its wire stays on it. That value must not be used
# -- as the new input. A connection belongs to the input the node was when the user made it. The description of the node
# -- ends with a record of that:
# --
# --     [connected 1a2b3c4d: 9f8e7d6c=pipe_material; 5e6f7a8b=fixture_effectiveness]
# --
# -- '1a2b3c4d' is the ID of the node, and '9f8e7d6c' a connection. The record is in the description because Grasshopper
# -- saves it in the file and copies it with the component. A connection which is not in the record yet belongs to the
# -- name of the node. That can be a label, because Rhino 8 replaces the names with the canvas labels when it loads a file.
# --
# -- Some inputs keep their name while the value means something else: a 'fuel' of 2 is oil or logs. Such an input has a
# -- 'meaning', and is recorded with it: '9f8e7d6c=fuel (wood boiler)'. The name of the node does not show the meaning, so
# -- the line before the record does, also when nothing is connected:
# --
# --     [input: fuel (wood boiler)]

_CURRENT = re.compile(r"\[input: ([^\[\]]*)\]\s*(?:\[connected .*\])?$")
_RECORD = re.compile(r"\[connected (\w+): (.*)\]$")
_UNKNOWN = "?"  # -- In a record: the connection was made for one of several inputs, and it is not known which


def _is_blank_label(_label):
    # type: (str) -> bool
    return not str(_label).strip("- ")


def _get_labels(_input_item):
    # type: (ComponentInput) -> List[str]
    """Return every label of an input: the one shown now, its name, the ones it had before, and what is recorded now.

    A name without a meaning is one of them: files from before there were meanings have only the name.
    """
    # -- 'getattr', because the input can come from the 'gh_io' of another package, in an older version.
    shown = getattr(_input_item, "nickname", None) or _input_item.name
    former = list(getattr(_input_item, "former_names", ()))
    return [shown, _input_item.name, _get_recorded_name(_input_item)] + former


def _get_recorded_name(_input_item):
    # type: (ComponentInput) -> str
    """Return how a connection to an input is recorded: 'fuel (wood boiler)', or only the name if it has no meaning."""
    meaning = getattr(_input_item, "meaning", None)
    return "{} ({})".format(_input_item.name, meaning) if meaning else _input_item.name


def _read_current_name(_node):
    # type: (Any) -> str
    """Return the recorded name of the input which a node is now."""
    match = _CURRENT.search(str(_node.Description))
    return match.group(1) if match else str(_node.Name)


def _short_id(_object):
    # type: (Any) -> str
    return str(_object.InstanceGuid)[:8]


def _read_record(_node):
    # type: (Any) -> Tuple[Optional[str], List[Tuple[str, str]]]
    """Return the node ID and the (connection, label) pairs recorded on a node."""
    match = _RECORD.search(str(_node.Description))
    if not match:
        return None, []
    return match.group(1), [tuple(pair.split("=", 1)) for pair in match.group(2).split("; ")]


def _get_connections(_node):
    # type: (Any) -> Tuple[List[str], List[str]]
    """Return the connections which give the node its value now, and those which would without a wire."""
    wires = [_short_id(source) for source in _node.Sources]
    values = [str(goo) for goo in _node.PersistentData.AllData(False)]  # -- Set on the node itself: no wire, so no ID
    typed = [md5("|".join(values).encode("utf-8")).hexdigest()[:8]] if values else []
    return (wires, typed) if wires else (typed, [])


def _assign_connections(_node, _input_item):
    # type: (Any, ComponentInput) -> List[Tuple[str, str]]
    """Return the node's connections, each with the input it was made for. The node is about to become '_input_item'."""
    input_labels = _get_labels(_input_item)
    node_id, recorded = _read_record(_node)
    labels = dict(recorded)
    current, replaced = _get_connections(_node)
    connections = current + replaced

    if node_id is not None and node_id != _short_id(_node):
        # -- A copy of a component. The sources copied with it have new IDs, in the same order.
        new = [connection for connection in connections if connection not in labels]
        left = [label for connection, label in recorded if connection not in connections]
        if len(new) != len(left):
            # -- Some sources were not copied. Do not guess: if the inputs differ, use no value until it is connected again.
            left = (left[:1] if len(set(left)) == 1 else [_UNKNOWN] if left else []) * len(new)
        labels.update(zip(new, left))

    # -- In a file from before there were records, the name can be a label which the user edited. Keep the record readable.
    name = " ".join(_read_current_name(_node).replace(";", ",").split())
    assigned = []
    for connection in connections:
        label = labels.get(connection, name)
        # -- A connection made while the node was no input ("-") belongs to the first input the node becomes.
        is_this_input = label in input_labels or _is_blank_label(label)
        assigned.append((connection, _get_recorded_name(_input_item) if is_this_input else label))
    return assigned


def _get_name_of_unused_value(_node):
    # type: (Any) -> Optional[str]
    """Return the name of the input the node's value was connected to, if that is another input. If not, None."""
    names = dict(_read_record(_node)[1])
    if not names:
        return None
    current_name = _read_current_name(_node)
    for connection in _get_connections(_node)[0]:
        name = names.get(connection, current_name)
        if name != current_name:
            return name
    return None


def _warn_about_missing_nodes(IGH, _input_items):
    # type: (IGH, List[ComponentInput]) -> None
    """Show one warning which names the inputs that have no node. Blank placeholders are not named.

    A component keeps its number of nodes in a saved file, so an older one can have too few for its type.
    """
    labels = [_get_labels(input_item)[0] for input_item in _input_items]
    missing = ["'{}'".format(label) for label in labels if not _is_blank_label(label)]
    if missing:
        IGH.warning(
            "This component has too few input nodes for its type. Not shown: {}. "
            "Replace it with a new one from the toolbar. "
            "If the new one shows this warning too, update Honeybee-PH.".format(", ".join(missing))
        )


def setup_component_inputs(IGH, _input_dict, _start_i=1, _end_i=20):
    # type: (IGH, Dict[int, ComponentInput], int, int) -> None
    """Dynamic GH component input node configuration.

    A value which was connected to another input, before the type changed, gets a warning here
    and is left out by 'get_component_input_values'.
    If the component has too few nodes for the inputs, one warning names the inputs without a node.

    Arguments:
    ----------
        * IGH (): The Grasshopper Interface object.
        * _input_dict (dict[int, ComponentInput]): The input dict with the field names
            and descriptions to use for the component input nodes.
        * _start_i (int): Optional starting node number. Default=1
        * _end_i (int): Optional ending node number. Default=20

    Returns:
    --------
        * None
    """
    for input_num in range(_start_i, _end_i):
        input_item = _input_dict.get(input_num, ComponentInput("-", "-"))

        try:
            input_node = IGH.ghenv.Component.Params.Input[input_num]
        except ValueError:
            # -- past end of component inputs
            _warn_about_missing_nodes(IGH, [_input_dict[i] for i in range(input_num, _end_i) if i in _input_dict])
            break

        label = _get_labels(input_item)[0]
        connections = _assign_connections(input_node, input_item)
        input_node.NickName = label
        input_node.Name = input_item.name
        input_node.Description = input_item.description
        recorded_name = _get_recorded_name(input_item)
        if recorded_name != input_item.name:
            input_node.Description += "\n\n[input: {}]".format(recorded_name)
        if connections:
            record = "; ".join("{}={}".format(*pair) for pair in connections)
            input_node.Description += "\n\n[connected {}: {}]".format(_short_id(input_node), record)
        input_node.Access = IGH.Grasshopper.Kernel.GH_ParamAccess(input_item.access)
        input_node.TypeHint = input_item.type_hint

        other_name = _get_name_of_unused_value(input_node)
        if other_name and not _is_blank_label(label):
            if not len(input_node.Sources):
                remedy = "clear the value and set it again"
            elif len(input_node.Sources) == 1:
                remedy = "disconnect the wire and connect it again"
            else:
                remedy = "disconnect all the wires and connect again the ones it needs"
            IGH.warning(
                "The value on '{0}' is not used. It was set for {1}, before the type changed. "
                "To use it for '{2}', {3}.".format(
                    label,
                    "another input" if other_name == _UNKNOWN else "'{}'".format(other_name),
                    label if recorded_name == input_item.name else recorded_name,
                    remedy,
                )
            )

    return None


def _get_component_input_value(_goo):
    # type: (Any) -> Union[None, float, str]
    """Return the value of one Grasshopper item, as a number if it is one. A null is None, like a blank input."""
    if _goo is None:
        return None
    try:
        input_value = _goo.Value
    except Exception:
        return str(_goo)

    if isinstance(input_value, str):
        # For some reason, floats come as Str?....
        try:
            return float(input_value)
        except ValueError:
            return input_value
    return input_value


def _get_items_of_this_run(ghenv, _index):
    # type: (Any, int) -> List[Any]
    """Return what a node gives to the current run of the component: one item, or all the items of a list input.

    A component runs once for each item or branch. Only Grasshopper's data access manager knows which ones belong
    to this run: 'VolatileData' holds those of every run.
    """
    node = ghenv.Component.Params.Input[_index]
    if str(node.Access) == "tree":
        return []  # -- Not supported. The input reads as blank, because one item would hide the rest of the tree.
    data_access = ghenv.DataAccessManager
    goo_type = Grasshopper.Kernel.Types.IGH_Goo
    try:
        if str(node.Access) == "list":
            items = System.Collections.Generic.List[goo_type]()
            data_access.GetDataList[goo_type](_index, items)
            return list(items)
        _, item = data_access.GetData[goo_type](_index, None)
        return [item]
    except Exception:
        # -- The type has just changed the access of the node (item or list). Grasshopper keeps the old access until the
        # -- next solve, and refuses to read the node with the new one.
        return list(node.VolatileData[0]) if node.VolatileData.PathCount else []


def get_component_input_values(ghenv):
    # type: (Any) -> Dict[str, Any]
    """Dynamic Component Input 'get' - pulls all the component input names/values into a dictionary.

    The values are those of the current run: a component with several items or branches runs once for each.
    A null item is None. In a list input it keeps its place, because lists can be matched by position.

    A value which was connected to another input, before the type changed, is left out: the
    input reads as if nothing is connected (see 'setup_component_inputs').

    Arguments:
    ----------
        * ghenv (): The Grasshopper ghenv variable.

    Returns:
    --------
        * dict[str, Any]: A dictionary of the component input node's user input values.

    """
    inputs = {}
    for i, node in enumerate(ghenv.Component.Params.Input):
        is_unused = _get_name_of_unused_value(node) is not None
        values = [] if is_unused else [_get_component_input_value(item) for item in _get_items_of_this_run(ghenv, i)]
        if str(node.Access) == "list":
            inputs[node.Name] = values
        else:
            inputs[node.Name] = values[0] if values else None

    return inputs
