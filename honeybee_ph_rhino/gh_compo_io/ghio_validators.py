# -*- coding: utf-8 -*-
# -*- Python Version: 2.7 -*-

"""Descriptors for validating and cleaning user-input into Grasshopper Components.

Basic Usage:
------------

class ZeroNotAllowedValidator(Validated): # Subclass from Validated
    def validate(self, name,  new_value, old_value):
        if new_value == 0:
            raise ValueError("Input for for '{}' may not be 0!".format(name))
        else:
            return new_value

class MyClassWithValidation(object):
    example = ZeroNotAllowedValidator(storage_name="example") # Class Attribute

>>> obj = MyClassWithValidation()
>>> obj.example = 0
>>> ValueError: Input for 'example' may not be 0!
"""

try:
    from typing import Any
except ImportError:
    pass  # IronPython 2.7

try:  # import the core honeybee dependencies
    from honeybee.typing import clean_and_id_ep_string, clean_ep_string
except ImportError as e:
    raise ImportError("\nFailed to import honeybee:\n\t{}".format(e))

try:
    from ph_units import converter, parser
except ImportError as e:
    raise ImportError("\nFailed to import ph-units:\n\t{}".format(e))


class Validated(object):
    """Base class for all Validator objects. Ensure all children have a 'validate' method.

    During __set__ the subclass's .validate() method will be run using the input value. Cleaning
    and type-checking or any other type of validation should take place within this method.
    The .validate() method should raise a ValueError if the input does not meet the specification.
    """

    def __init__(self, storage_name, default=None, **kwargs):
        # type: (str, Any, dict[str, Any]) -> None
        self.storage_name = storage_name  # normally the same as the Class Attribute
        self.default = default

        # -- Also accept arbitrary additional args which can be used
        # -- by child classes during validation.
        for _k, _v in kwargs.items():
            setattr(self, _k, _v)

    def __set__(self, instance, value):
        """Set the value on the instance. Runs a .validate() method on self to
        allow for subclasses to implement custom input validation.

        Arguments:
        ----------
            * instance: The descriptor class variable.
            * value: The value to validate and set.
        """
        value = self.validate(
            name=self.storage_name,
            new_value=value,
            old_value=instance.__dict__.get(self.storage_name, None),
        )
        instance.__dict__[self.storage_name] = value

    def __get__(self, instance, owner):
        """
        Arguments:
        ---------
            * instance: The descriptor class variable.
            * owner: The Class which has the descriptor as a class variable.
        """
        return instance.__dict__[self.storage_name]

    def validate(self, name, new_value, old_value):
        """Return validated input value, or raise an error.

        Arguments:
        ---------
            * name: The Class-Attribute's name. Mostly used for Error messages.
            * new_value: The new value to validate.
            * old_value: The original value of the descriptor, sometimes useful
                for returning if 'new_value' is None, or similar.
        """
        raise NotImplementedError("Error: Must implement the .validated() method on subclass of Validated.")

    def __str__(self):
        return "Validated[{}](storage_name={})".format(self.__class__.__name__, self.storage_name)


class NotNone(Validated):
    """A value which may not be None."""

    def validate(self, name, new_value, old_value):
        if new_value is not None:
            return new_value

        if old_value is not None:
            return old_value

        raise ValueError("Error: value for {} may not be None.".format(name))


class HBName(Validated):
    """A String which is valid as an HB-Room or HB-Model display name."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return clean_and_id_ep_string(self.default)
            except:
                return old_value

        # No spaces, no leading or trailing whitespace
        new_value = str(new_value).strip().replace(" ", "_")
        new_value = clean_ep_string(new_value)

        if not new_value:
            raise ValueError("Error: input for {} cannot be blank.".format(name))

        return new_value


class IntegerNonZero(Validated):
    """An Integer value which is not allowed to be zero."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return int(self.default)
            except:
                return old_value

        try:
            new_value = int(new_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed."
                "Supply positive integer only.".format(new_value, type(new_value))
            )

        if new_value < 1:
            raise ValueError("Error: input for '{}' cannot be zero or negative.".format(name))

        return new_value


class IntegerPositiveValueOrZero(Validated):
    """A Positive Integer value (or Zero)."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return int(self.default)
            except:
                return old_value

        try:
            new_value = int(new_value)
        except:
            raise ValueError(
                "Error: input '{}' of type: '{}' is not allowed."
                "Supply positive integer values only.".format(new_value, type(new_value))
            )

        if new_value < 0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return new_value


class Selection(Validated):
    """The number of one of the 'options' (["1-On-Site", "2-Off-Site"]), given as '1', '1.0' or '1-On-Site'.

    Any other number is refused, and so is a number with the name of another option ('1-Off-Site').
    A missing or blank input gives the 'default'.
    """

    @staticmethod
    def _split(_text):
        # type: (Any) -> tuple[str, str]
        """Return the number, and the name in lower case with only its letters and digits."""
        number, _, name = str(_text).partition("-")
        return number.strip(), "".join(c for c in name.lower() if c.isalnum())

    def validate(self, name, new_value, old_value):
        # -- Grasshopper passes a null item on as the text 'None'. 0 is not blank: it is not an option.
        if new_value is None or str(new_value).strip().lower() in ("", "none"):
            return self.default

        input_number, input_name = self._split(new_value)
        options = [self._split(option) for option in self.options]
        with_number = [number for number, _ in options if input_number in (number, number + ".0")]
        with_name = [number for number, option_name in options if input_name == option_name]
        if with_number and with_name in ([], with_number):
            return int(with_number[0])

        raise ValueError(
            "Error: input '{}' for '{}' is not supported. Please input one of:\n{}".format(
                new_value, name, "\n".join(self.options)
            )
        )


class Float(Validated):
    """A Floating Point value of any value (positive or negative)"""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        try:
            new_value = float(new_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        return new_value


class FloatNonZero(Validated):
    """A Floating Point value which is not allowed to be zero."""

    tolerance = 0.0001

    def validate(self, name, new_value, old_value):
        if new_value is None:
            try:
                return float(self.default)
            except:
                return old_value

        try:
            new_value = float(new_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed."
                "Supply float values only.".format(new_value, type(new_value))
            )

        if new_value - 0.0 < self.tolerance:
            raise ValueError("Error: input for '{}' cannot be zero.".format(name))

        return new_value


class FloatPositiveValue(Validated):
    """A Floating Point value which is not allowed to be negative"""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            try:
                return float(self.default)
            except:
                return old_value

        try:
            new_value = float(new_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed."
                "Supply float values only.".format(new_value, type(new_value))
            )

        if new_value < 0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return new_value


class FloatPercentage(Validated):
    """A Floating Point value which is between 0.0 and 1.0"""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        try:
            new_value = float(new_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed."
                "Supply float values only.".format(new_value, type(new_value))
            )

        # -- If the value is passed in as 0<->100, try and divide it
        # -- (but a sum of fractions may round to just over 1.0: that is all of it, not 1%)
        if 1.0 < new_value < 1.0 + 1e-6:
            new_value = 1.0
        elif 1.0 < new_value <= 100.0:
            new_value = new_value / 100

        if not 0.0 <= new_value <= 1.0:
            raise ValueError("Error: input for '{}' must be between 0.0 and 1.0".format(name))

        return new_value


class FloatMax24(Validated):
    """A Floating Point value which is less than 24.0"""

    tolerance = -0.0001

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        try:
            new_value = float(new_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed."
                "Supply float values only.".format(new_value, type(new_value))
            )

        if 24.0 - new_value < self.tolerance:
            raise ValueError("Error: input for '{}' cannot be greater than 24.".format(name))

        return new_value


class Boolean(Validated):
    """A boolean value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            if old_value is not None:
                return old_value
            if self.default is not None:
                return self.default
            return False

        if isinstance(new_value, bool):
            return new_value

        if isinstance(new_value, (int, float)):
            return bool(new_value)

        if isinstance(new_value, str):  # accept other notations of True/False values from string
            value = new_value.strip().lower()
            if value in ("true", "yes", "y", "on", "1"):
                return True
            if value in ("false", "no", "n", "off", "0"):
                return False

        raise ValueError("Error: input for '{}' must be a boolean value.".format(name))


# --- Unit converters ---------------------------------------------------------


class UnitM(Validated):
    """A Meter value (float) of any value (positive or negative)."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert to Meters
        result = converter.convert(input_value, input_units or "M", "M")

        print("Converting: {} -> {:.4f} M".format(new_value, result))

        return result


class UnitM2(Validated):
    """A Meter-squared area (float) of any value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert to Meters
        result = converter.convert(input_value, input_units or "M2", "M2")

        print("Converting: {} -> {:.4f} M2".format(new_value, result))

        return result


class UnitMM(Validated):
    """A Millimeter value (float) of any value (positive or negative)."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert to MilliMeters
        result = converter.convert(input_value, input_units or "MM", "MM")

        print("Converting: {} -> {:.4f} MM".format(new_value, result))

        return result


class UnitW_MK(Validated):
    """A W/MK conductivity value (float) of any value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "W/MK", "W/MK")

        print("Converting: {} -> {:.4f} W/MK".format(new_value, result))

        return result


class UnitW_M2K(Validated):
    """A W/M2K U-Value value (float) of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "W/M2K", "W/M2K")

        print("Converting: {} -> {:.4f} W/M2K".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitW_K(Validated):
    """A W/K heat loss value (float) of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert to Meters
        result = converter.convert(input_value, input_units or "W/K", "W/K")

        print("Converting: {} -> {:.4f} W/K".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitDeltaC(Validated):
    """A Delta Degree Celsius value (float) of any value (positive or negative)."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert to Meters
        result = converter.convert(input_value, input_units or "DELTA-C", "DELTA-C")

        print("Converting: {} -> {:.4f} Delta-C".format(new_value, result))

        return result


class UnitDegreeC(Validated):
    """A Degree Celsius value (float) of any value (positive or negative)."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert to Meters
        result = converter.convert(input_value, input_units or "C", "C")

        print("Converting: {} -> {:.4f} C".format(new_value, result))

        return result


class UnitMeterPerSecond(Validated):
    """A Meter-per-Second value (float) of any value (positive or negative)."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert to Meters
        result = converter.convert(input_value, input_units or "M/S", "M/S")

        print("Converting: {} -> {:.4f} meter/second".format(new_value, result))

        return result


class UnitWH_M3(Validated):
    """A Wh/M3 (W/m3-hr) Fan Elec. Efficiency (float) of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "WH/M3", "WH/M3")

        print("Converting: {} -> {:.4f} WH/M3".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitKWH(Validated):
    """A kWH Energy value of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "KWH", "KWH")

        print("Converting: {} -> {:.4f} KWH".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitKWH_M2(Validated):
    """A kWH/M2 Energy Demand of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "KWH/M2", "KWH/M2")

        print("Converting: {} -> {:.4f} KWH/M2".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitW_M2(Validated):
    """A W/M2 Load of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "W/M2", "W/M2")

        print("Converting: {} -> {:.4f} W/M2".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitM3_S(Validated):
    """A M3/Second Airflow of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "M3/S", "M3/S")

        print("Converting: {} -> {:.4f} M3/S".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitKW(Validated):
    """A KW power of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "KW", "KW")

        print("Converting: {} -> {:.4f} KW".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitW(Validated):
    """A W power of any positive value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "W", "W")

        print("Converting: {} -> {:.4f} W".format(new_value, result))

        # -- Make sure its positive
        if result and result < 0.0:
            raise ValueError("Error: input for '{}' cannot be negative.".format(name))

        return result


class UnitKG_M2(Validated):
    """A KG/M2 concentration value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "KG/M2", "KG/M2")

        print("Converting: {} -> {:.4f} KG/M2".format(new_value, result))

        return result


class UnitCost_M2(Validated):
    """A Cost/M2 concentration value."""

    def validate(self, name, new_value, old_value):
        if new_value is None:
            # If the user passed a 'default' attribute, try and use that
            try:
                return float(self.default)
            except:
                return old_value

        input_value, input_units = parser.parse_input(str(new_value))

        # -- Make sure the value is a float
        try:
            input_value = float(input_value)
        except:
            raise ValueError(
                "Error: input {} of type: {} is not allowed." "Supply float only.".format(new_value, type(new_value))
            )

        # -- Convert units
        result = converter.convert(input_value, input_units or "COST/M2", "COST/M2")

        print("Converting: {} -> {:.4f} COST/M2".format(new_value, result))

        return result
