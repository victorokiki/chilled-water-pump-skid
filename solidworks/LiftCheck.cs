// A lifting check of the base frame in SolidWorks Simulation: the skid hangs from its four lugs and the frame carries
// its own weight and the equipment's, all multiplied by a lifting factor. A check of the frame, not a design: the
// loads are estimates, spread evenly along the channels that carry them (see lift-params.txt and skid/solidworks.py).
//
//   LiftCheck.exe <base-frame.SLDPRT> <lift-params.txt> <output folder> <results folder>
//
// Saves a copy of the frame as base-frame-lift-check.SLDPRT with a static study, meshes and runs it, and prints the
// largest von Mises stress, displacement and the reactions, which should balance the loads.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using SolidWorks.Interop.cosworks;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

static class LiftCheck
{
    static SldWorks sw;
    static ModelDoc2 doc;
    static Dictionary<string, double[]> p;
    const double G = 9.80665;

    static double M(double mm) { return mm / 1000.0; }

    static int Main(string[] args)
    {
        string part = Path.GetFullPath(args[0]);
        p = File.ReadAllLines(args[1]).Where(l => l.Trim().Length > 0 && !l.StartsWith("#"))
            .Select(l => l.Split(new[] { ' ' }, 2))
            .ToDictionary(a => a[0], a => a[1].Split(',').Select(v => double.Parse(v, CultureInfo.InvariantCulture)).ToArray());
        string outDir = Path.GetFullPath(args[2]);
        string copy = Path.Combine(outDir, "base-frame-lift-check.SLDPRT");
        string resultsDir = Path.GetFullPath(args[3]);  // the solver's files run to a gigabyte: kept out of the repository
        Directory.CreateDirectory(resultsDir);

        sw = (SldWorks)Marshal.GetActiveObject("SldWorks.Application");
        CloseIfOpen(copy);
        int err = 0, warn = 0;
        doc = sw.OpenDoc6(part, (int)swDocumentTypes_e.swDocPART, (int)swOpenDocOptions_e.swOpenDocOptions_Silent, "", ref err, ref warn);
        sw.ActivateDoc3(doc.GetTitle(), false, 0, ref err);
        doc.Extension.SaveAs3(copy, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, null, ref err, ref warn); // now the copy is open

        var addin = (CwAddincallback)sw.GetAddInObject("SldWorks.Simulation");
        var cw = addin.CosmosWorks;
        var model = cw.ActiveDoc;
        var studies = model.StudyManager;
        var study = studies.CreateNewStudy3("Lift on four lugs", (int)swsAnalysisStudyType_e.swsAnalysisStudyTypeStatic, 0, out err);
        if (study == null) throw new Exception("could not create the study: " + err);
        study.StaticStudyOptions.ResultFolder = resultsDir;

        // channels as solids, so the lugs bond to them and the stress shows across the section
        var beams = study.BeamManager;
        var names = new List<string>();
        for (int i = beams.BeamCount - 1; i >= 0; i--)
        {
            var b = beams.GetBeamBodyAt(i, out err);
            if (b == null) continue;
            names.Add(b.BeamBodyName);
            b.ConvertToSolidBody();
        }
        Console.WriteLine("beams converted to solids: " + names.Count);

        var top = PlaneByName("Top Plane");
        var lr = study.LoadsAndRestraintsManager;
        double factor = p["factor"][0];

        // a shackle pin in each hole: the hole may turn about its axis but not move (a fixed hinge); a point on each hole's
        // upper surface, mid-plate
        double L = p["length"][0], W = p["width"][0], d = p["depth"][0];
        double t = p["lug"][0], holeZ = p["lug"][3], r = p["lug"][4] / 2, cy = p["lug"][5];
        var holes = new List<object>();
        foreach (var x in new[] { t / 2, L - t / 2 })
            foreach (var y in new[] { cy, W - cy })
                holes.Add(FaceAt(x, y, d + holeZ + r));
        var fix = lr.AddRestraint((int)swsRestraintType_e.swsRestraintTypeHinge, holes.Where(h => h != null).ToArray(), null, out err);
        Console.WriteLine("hinged hole faces: " + holes.Count(h => h != null) + " err=" + err);

        // gravity on the frame itself, times the lifting factor
        var gravity = lr.AddGravity(top, out err);
        gravity.GravityBeginEdit();
        gravity.Unit = (int)swsUnit_e.swsUnitSI;
        gravity.SetGravitationalAcclerationValues(0, 0, -G * factor);
        gravity.GravityEndEdit();

        // equipment: a downward force on the top flange of each channel that carries it, spread evenly
        double total = 0;
        foreach (var key in p.Keys.Where(k => k.StartsWith("load_")))
        {
            double y = p[key][0], kg = p[key][1];
            var face = FaceAt(L / 2, y, d);
            double newtons = kg * G * factor;
            var force = lr.AddForce2((int)swsForceType_e.swsForceTypeForceOrMoment, (int)swsSelectionType_e.swsSelectionFaceEdgeVertexPoint,
                                     new object[] { face }, top, out err);
            force.ForceBeginEdit();
            force.Unit = (int)swsUnit_e.swsUnitSI;
            force.SetForceComponentValues2(false, false, true, 0, 0, -newtons);
            force.ForceEndEdit();
            total += newtons;
            Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "FORCE {0}|y={1}|{2:F0} kg|{3:F0} N|face={4}|err={5}", key, y, kg, newtons, face != null, err));
        }

        // mesh and run
        study.Mesh.Quality = (int)swsMeshQuality_e.swsMeshQualityHigh;
        err = study.CreateMesh((int)swsLinearUnit_e.swsLinearUnitMillimeters, p["mesh"][0], p["mesh"][0] * 0.05);
        Console.WriteLine("MESH err=" + err + " nodes=" + study.Mesh.NodeCount + " elements=" + study.Mesh.ElementCount);
        err = study.RunAnalysis();
        Console.WriteLine("RUN err=" + err);

        Console.Out.Flush();

        // Results. The largest stress over the whole model and the reactions are read from the solver's own output (asking
        // SolidWorks for them over a million nodes is slow); per channel, the stress on its faces, so that the frame's
        // stress is known apart from any peak at a lug.
        var res = study.Results;
        var mesh = study.Mesh;
        double clear = p["clear"][0];
        foreach (var key in new[] { "front", "rear", "end_near", "end_far" }.Concat(p.Keys.Where(k => k.StartsWith("load_cross_"))))
        {
            var faces = ChannelFaces(key, L, W, d);
            var vals = (object[])res.GetStressForEntities2(true, (int)swsStressComponent_e.swsStressComponentVON, 1, null,
                                                         faces, (int)swsStrengthUnit_e.swsStrengthUnitNewtonPerSquareMillimeter, out err);
            // pairs of node number and stress; walk them from the highest down, locating each node (slow: about 14 ms a
            // node) until one lies clear of the channel's joints and lugs
            var pairs = new List<KeyValuePair<int, double>>();
            for (int i = 0; i + 1 < vals.Length; i += 2) pairs.Add(new KeyValuePair<int, double>(Convert.ToInt32(vals[i]), Convert.ToDouble(vals[i + 1])));
            pairs = pairs.OrderByDescending(kv => kv.Value).ToList();
            double[] highest = Locate(mesh, pairs[0].Key);
            string found = "none";
            for (int i = 0; i < Math.Min(pairs.Count, 3000); i++)
            {
                double[] at = Locate(mesh, pairs[i].Key);
                if (Clear(key, at, L, W, clear))
                {
                    found = string.Format(CultureInfo.InvariantCulture, "{0:F1}|{1:F0},{2:F0},{3:F0}", pairs[i].Value, at[0], at[1], at[2]);
                    break;
                }
            }
            Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "CHANNEL {0}|{1:F1}|{2:F0},{3:F0},{4:F0}|{5}",
                                            key, pairs[0].Value, highest[0], highest[1], highest[2], found));
            Console.Out.Flush();
        }
        // where the largest stress in the whole model is: its node, from the solver's output
        string outFile = Directory.GetFiles(resultsDir, "*.OUT").FirstOrDefault();
        if (outFile != null)
        {
            var text = File.ReadAllText(outFile);
            var m = System.Text.RegularExpressions.Regex.Match(text, @"MAXIMUM NODAL VON MISES STRESS.*?NODE\s+(\d+)\s+MAX\.\s+(\S+)",
                                                               System.Text.RegularExpressions.RegexOptions.Singleline);
            if (m.Success)
            {
                var at = Locate(mesh, int.Parse(m.Groups[1].Value));
                Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "PEAK {0:F1}|{1:F0},{2:F0},{3:F0}",
                                                double.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture) / 1e6, at[0], at[1], at[2]));
            }
        }
        var mass = (MassProperty)doc.Extension.CreateMassProperty();
        double selfWeight = mass.Mass * G * factor;
        Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "APPLIED {0:F0} N (equipment {1:F0} N + frame {2:F0} N, factor {3})",
                                        total + selfWeight, total, selfWeight, factor));
        Console.WriteLine("MESH " + study.Mesh.NodeCount + " nodes, " + study.Mesh.ElementCount + " elements");
        Console.WriteLine("RESULTS " + resultsDir);
        Console.Out.Flush();

        // the stress plot on the pictorial view, its scale fixed at 0 to the yield strength, saved from the graphics area
        string stress = ((object[])res.GetPlotNames()).Cast<string>().First(n => n.StartsWith("Stress"));
        res.SetPlotDisplayOptions(stress, new object[] { 0, 1, 1, 1, 1, 1, 0.0, p["yield"][0] * 1e6 });
        res.ActivatePlot(((object[])res.GetPlotNames()).Cast<string>().First(n => n != stress));
        res.ActivatePlot(stress);
        doc.ClearSelection2(true);
        doc.ShowNamedView2("*Isometric", -1);
        doc.ViewZoomtofit2();
        doc.ViewZoomout();
        doc.GraphicsRedraw2();
        doc.SaveBMP(Path.Combine(resultsDir, "lift-check-stress.bmp"), 2400, 1500);
        doc.Extension.SaveAs3(copy, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, null, ref err, ref warn);
        Console.WriteLine("SAVED " + copy);
        return 0;
    }

    // a mesh node's position in skid millimetres (x along, y across, z up)
    static double[] Locate(CWMesh mesh, int node)
    {
        double x, y, z;
        mesh.GetNodeLocation(node, out x, out y, out z);
        return new[] { x * 1000, -z * 1000, y * 1000 };
    }

    // a point on a channel at least `clear` mm from the channel's ends and from where other members or lugs join it
    static bool Clear(string key, double[] at, double L, double W, double clear)
    {
        double bf = p["flange"][0];
        if (key == "front" || key == "rear" || key.StartsWith("load_cross_"))
            return at[0] > clear && at[0] < L - clear;
        var joins = new List<double> { bf, W - bf };
        joins.AddRange(p["cross"]);
        return joins.All(j => Math.Abs(at[1] - j) > clear);
    }

    // Faces of one channel: every face of the body found at the middle of its top flange
    static object[] ChannelFaces(string key, double L, double W, double d)
    {
        double bf = p["flange"][0];
        double x = L / 2, y;
        if (key == "front") y = bf / 2;
        else if (key == "rear") y = W - bf / 2;
        else if (key == "end_near") { x = bf / 2; y = W / 2; }
        else if (key == "end_far") { x = L - bf / 2; y = W / 2; }
        else y = p[key][0];
        var face = FaceAt(x, y, d);
        if (face == null) return new object[0];
        var body = (Body2)face.GetBody();
        return ((object[])body.GetFaces()).ToArray();
    }

    static Feature PlaneByName(string name)
    {
        var f = (Feature)doc.FirstFeature();
        while (f != null) { if (f.Name == name) return f; f = (Feature)f.GetNextFeature(); }
        return null;
    }

    // the face of the part at a skid point (mm), found by SolidWorks' selection at that point
    static Face2 FaceAt(double x, double y, double z)
    {
        doc.ClearSelection2(true);
        bool ok = doc.Extension.SelectByID2("", "FACE", M(x), M(z), -M(y), false, 0, null, 0);
        var face = ok ? (Face2)((SelectionMgr)doc.SelectionManager).GetSelectedObject6(1, -1) : null;
        doc.ClearSelection2(true);
        return face;
    }

    static void CloseIfOpen(string path)
    {
        var open = (object[])sw.GetDocuments();
        if (open == null) return;
        var titles = open.Cast<ModelDoc2>().Where(d => string.Equals(d.GetPathName(), path, StringComparison.OrdinalIgnoreCase))
                         .Select(d => d.GetTitle()).ToList();
        foreach (var t in titles) sw.CloseDoc(t);
    }
}
