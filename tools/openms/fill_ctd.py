import collections
import json
import operator
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from functools import reduce  # forward compatibility for Python 3

from CTDopts.CTDopts import (
    _Choices,
    _InFile,
    _Null,
    _NumericRange,
    CTDModel,
    CTDTYPE_TO_TYPE,
)


def getFromDict(dataDict, mapList):
    return reduce(operator.getitem, mapList, dataDict)


def setInDict(dataDict, mapList, value):
    getFromDict(dataDict, mapList[:-1])[mapList[-1]] = value


def mergeDicts(d, e):
    """
    insert values from the dict e into dict d
    no values of d are overwritten
    """
    for k, v in e.items():
        if (k in d and isinstance(d[k], dict) and isinstance(e[k], collections.abc.Mapping)):
            mergeDicts(d[k], e[k])
        elif k not in d:
            d[k] = e[k]
        else:
            sys.stderr.write("fill_ctd.py: could not merge key %s for %s in %s" % (k, d, e))
            sys.exit(1)


def _json_object_hook_noenvlookup(d):
    return _json_object_hook(d, envlookup=False)


def _json_object_hook(d, envlookup=True):
    """
    wee helper to transform the json written by galaxy
    while loading
    - True/False (bool objects) -> "true"/"false" (lowercase string)
    - data inputs with multiple and optional true give [None] if no file is given -> []
    - None -> "" (empty string)
    - replace bash expressions (if envlookup is True):
      - environment variables (need to consist capital letters and _) by their value
      - expressions
    """
    for k in d.keys():
        # if type(d[k]) is bool:
        #     d[k] = str(d[k]).lower()
        # else
        if type(d[k]) is list and len(d[k]) == 1 and d[k][0] is None:
            d[k] = []
        elif d[k] is None:
            d[k] = ""
        elif envlookup and type(d[k]) is str and d[k].startswith("$"):
            m = re.fullmatch(r"\$([A-Z_]+)", d[k])
            if m:
                d[k] = os.environ.get(m.group(1), "")
                continue
            m = re.fullmatch(r"\$(\{[A-Z_]+):-(.*)\}", d[k])
            if m:
                d[k] = os.environ.get(m.group(1), m.group(2))
                continue

            try:
                p = subprocess.run("echo %s" % d[k], shell=True, check=True, stdout=subprocess.PIPE, encoding="utf8")
                d[k] = p.stdout.strip()
            except subprocess.CalledProcessError:
                sys.stderr.write("fill_ctd error: Could not evaluate %s" % d[k])
                continue
    return d


def qstring2list(qs):
    """
    transform a space separated string that is quoted by " into a list
    """
    lst = list()
    qs = qs.split(" ")
    quoted = False
    for p in qs:
        if p == "":
            continue
        if p.startswith('"') and p.endswith('"'):
            lst.append(p[1:-1])
        elif p.startswith('"'):
            quoted = True
            lst.append(p[1:] + " ")
        elif p.endswith('"'):
            quoted = False
            lst[-1] += p[:-1]
        else:
            if quoted:
                lst[-1] += p + " "
            else:
                lst.append(p)
    return lst


def fix_underscores(args):
    if type(args) is dict:
        for k in list(args.keys()):
            v = args[k]
            if type(v) is dict:
                fix_underscores(args[k])
            if k.startswith("_"):
                args[k[1:]] = v
                del args[k]
    elif type(args) is list:
        for i, v in enumerate(args):
            if type(v) is dict:
                fix_underscores(args[i])


# CTD types that CTDopts cannot parse but that are equivalent to one it can.
# "output-dir" is what OpenMS 3.6 writes for a parameter that names a directory;
# for CTDopts it is a string exactly like "output-prefix" (a prefix that ends with
# a separator, see aux/retype_output_dirs.py).  Retyping keeps the parameter
# instead of dropping it, so the wrapper can pass -out_txt:directory.
RETYPE = {"output-dir": "output-prefix"}


def normalise_ctd_types(path):
    """Retype, and only as a last resort drop, CTD parameters of unknown type.

    OpenMS 3.6 writes parameters of type "output-dir" and CTDopts aborts with

        KeyError: 'output-dir'

    for the whole model, i.e. for the whole tool.  The CTDs used for the
    generation get the same treatment (aux/retype_output_dirs.py), but the
    wrapper asks the binary for a *fresh* CTD at run time, so the normalisation
    has to happen here as well.  Known types are taken from CTDopts itself, so a
    future OpenMS parameter type is dropped without touching this script.
    """
    tree = ET.parse(path)
    changed = []
    for parent in tree.iter():
        for child in list(parent):
            if child.tag not in ("ITEM", "ITEMLIST"):
                continue
            child_type = child.get("type")
            if child_type in CTDTYPE_TO_TYPE:
                continue
            if child_type in RETYPE:
                child.set("type", RETYPE[child_type])
                changed.append("{} (type {} -> {})".format(child.get("name"), child_type, RETYPE[child_type]))
            else:
                changed.append("{} (type {} dropped)".format(child.get("name"), child_type))
                parent.remove(child)
    if not changed:
        return path
    sys.stderr.write("fill_ctd.py: normalised CTD parameters: %s\n" % ", ".join(changed))
    normalised = path + ".normalised.ctd"
    tree.write(normalised, encoding="utf-8", xml_declaration=True)
    return normalised


# the CTD to rewrite at the end (the wrapper hands it to -ini)
output_ctd = sys.argv[1]
input_ctd = normalise_ctd_types(output_ctd)

# load user specified parameters from json
with open(sys.argv[2]) as fh:
    args = json.load(fh, object_hook=_json_object_hook_noenvlookup)

# load hardcoded parameters from json
with open(sys.argv[3]) as fh:
    hc_args = json.load(fh, object_hook=_json_object_hook)

# insert the hc_args into the args
mergeDicts(args, hc_args)

# put the contents of the advanced options section into the main dict
if "adv_opts" in args:
    args.update(args["adv_opts"])
    del args["adv_opts"]

# IDMapper has in and spectra:in params, in is used in out as format_source",
# which does not work in Galaxy: https://github.com/galaxyproject/galaxy/pull/9493"
# therefore hardcoded params change the name of spectra:in to spectra:_in
# which is corrected here again
# TODO remove once PR is in and adapt profile accordingly
fix_underscores(args)

model = CTDModel(from_file=input_ctd)

# transform values from json that correspond to
# - old style booleans (string + restrictions) -> transformed to a str
# - new style booleans that get a string (happens for hidden parameters [-test])
#   are transformed to a bool
# - unrestricted ITEMLIST which are represented as strings
#   ("=quoted and space separated) in Galaxy -> transform to lists
# - optional data input parameters that have defaults and for which no
#   value is given -> overwritte with the default
for p in model.get_parameters():

    # check if the parameter is in the arguments from the galaxy tool
    # (from the json file(s)), since advanced parameters are absent
    # if the conditional is set to basic parameters
    try:
        getFromDict(args, p.get_lineage(name_only=True))
    except KeyError:
        # few tools use dashes in parameters which are automatically replaced
        # by underscores by Galaxy. in these cases the dictionary needs to be
        # updated (better: then dash and the underscore variant are in the dict)
        # TODO might be removed later https://github.com/OpenMS/OpenMS/pull/4529
        try:
            lineage = [_.replace("-", "_") for _ in p.get_lineage(name_only=True)]
            val = getFromDict(args, lineage)
        except KeyError:
            continue
        else:
            setInDict(args, p.get_lineage(name_only=True), val)

    if p.type is str and type(p.restrictions) is _Choices and set(p.restrictions.choices) == set(["true", "false"]):
        v = getFromDict(args, p.get_lineage(name_only=True))
        setInDict(args, p.get_lineage(name_only=True), str(v).lower())
    elif p.type is bool:
        v = getFromDict(args, p.get_lineage(name_only=True))
        if isinstance(v, str):
            v = (v.lower() == "true")
            setInDict(args, p.get_lineage(name_only=True), v)
    elif p.is_list and (p.restrictions is None or type(p.restrictions) is _NumericRange):
        v = getFromDict(args, p.get_lineage(name_only=True))
        if type(v) is str:
            setInDict(args, p.get_lineage(name_only=True), qstring2list(v))
    elif p.type is _InFile and not (p.default is None or type(p.default) is _Null):
        v = getFromDict(args, p.get_lineage(name_only=True))
        if v in [[], ""]:
            setInDict(args, p.get_lineage(name_only=True), p.default)
    elif p.type in (int, float) and not (p.default is None or type(p.default) is _Null):
        # Optional numeric parameters arrive here as "" when they were left
        # empty in the form (see _json_object_hook: None -> "").  Writing ""
        # into the CTD makes OpenMS parse an active filter value (e.g. 0)
        # instead of disabling the filter, silently dropping identifications
        # (e.g. IDFilter -score:protein).  Restore the CTD default, which for
        # the "NAN to disable" style parameters is NaN.
        v = getFromDict(args, p.get_lineage(name_only=True))
        if v == "":
            setInDict(args, p.get_lineage(name_only=True), p.default)

model.write_ctd(output_ctd, arg_dict=args)
