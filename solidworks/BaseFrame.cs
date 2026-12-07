// The skid's base frame in SolidWorks: a weldment of AISC C6x10.5 channels from SolidWorks' own profile library, with
// four lifting lugs, in ASTM A36. Run by `python -m skid.solidworks`, which writes the frame's dimensions from the 3D
// model to frame-params.txt and passes its path and the output folder. Needs SolidWorks 2025 running.
//
//   BaseFrame.exe <frame-params.txt> <output folder>
//
// Writes base-frame.SLDPRT, then prints the bodies it made and the cut list, which the Python side checks against the
// model. Skid axes are X along, Y across, Z up; SolidWorks' are X, Y up, Z towards the viewer, so a skid point (x, y, z)
// is SolidWorks (x, z, -y). The frame is laid out in a sketch on the Top Plane, where sketch (x, y) is skid (x, y).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

static class BaseFrame
{
    const string Template = @"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\templates\MBD\part 1001mm and larger.prtdot";
    const string Profile = @"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\Weldment Profiles\ansi\c channel.sldlfp";
    const string Size = "C6x10.5";

    static SldWorks sw;
    static ModelDoc2 doc;
    static Dictionary<string, double[]> p;

    static double P(string key) { return p[key][0]; }
    static double M(double mm) { return mm / 1000.0; }

    static int Main(string[] args)
    {
        p = File.ReadAllLines(args[0]).Where(l => l.Trim().Length > 0 && !l.StartsWith("#"))
            .Select(l => l.Split(new[] { ' ' }, 2))
            .ToDictionary(a => a[0], a => a[1].Split(',').Select(v => double.Parse(v, CultureInfo.InvariantCulture)).ToArray());
        string outDir = Path.GetFullPath(args[1]);
        string partPath = Path.Combine(outDir, "base-frame.SLDPRT");

        sw = (SldWorks)Marshal.GetActiveObject("SldWorks.Application");
        CloseFolder(outDir);  // the part and the drawing that references it
        CloseUnsavedParts();
        doc = (ModelDoc2)sw.NewDocument(Template, 0, 0, 0);
        if (doc == null) { Console.WriteLine("ERROR could not create a part"); return 1; }

        Members();
        Lugs();
        Finish(partPath);
        return 0;
    }

    static void CloseUnsavedParts()
    {
        var open = (object[])sw.GetDocuments();
        if (open == null) return;
        var titles = open.Cast<ModelDoc2>().Where(d => d.GetPathName() == "" && d.GetType() == (int)swDocumentTypes_e.swDocPART)
                         .Select(d => d.GetTitle()).ToList();
        foreach (var t in titles) sw.CloseDoc(t);
    }

    static void CloseFolder(string folder)
    {
        var open = (object[])sw.GetDocuments();
        if (open == null) return;
        var docs = open.Cast<ModelDoc2>().Where(d => d.GetPathName().StartsWith(folder, StringComparison.OrdinalIgnoreCase)).ToList();
        foreach (var d in docs.OrderBy(d => d.GetType() == (int)swDocumentTypes_e.swDocDRAWING ? 0 : 1)) sw.CloseDoc(d.GetTitle());
    }

    // Channels: one structural-member group per channel, so none is trimmed against another. SolidWorks puts the web on
    // the sketch line, the toes to the left of the line's direction and the channel standing up from the sketch plane,
    // so each line runs in the direction that turns the toes inwards. Lines stop short of each other by the flange
    // width, so every member is its cut length.
    static void Members()
    {
        double L = P("length"), W = P("width"), bf = P("flange");
        var lines = new List<double[]>
        {
            new[] { 0, 0, L, 0 },               // front, toes +Y
            new[] { L, W, 0, W },               // rear, toes -Y
            new[] { 0, W - bf, 0, bf },         // end at x = 0, toes +X
            new[] { L, bf, L, W - bf },         // end at x = L, toes -X
        };
        foreach (var yc in p["cross"]) lines.Add(new[] { bf, yc - bf / 2, L - bf, yc - bf / 2 }); // cross, toes +Y

        var fm = doc.FeatureManager;
        var sm = doc.SketchManager;
        fm.InsertWeldmentFeature();
        doc.Extension.SelectByID2("Top Plane", "PLANE", 0, 0, 0, false, 0, null, 0);
        sm.InsertSketch(true);
        sm.AddToDB = true;
        var made = lines.Select(l => (SketchSegment)sm.CreateLine(M(l[0]), M(l[1]), 0, M(l[2]), M(l[3]), 0)).ToList();
        sm.AddToDB = false;
        // dimensions the drawing can import: overall length and width, and each cross channel's web from the front
        sw.SetUserPreferenceToggle((int)swUserPreferenceToggle_e.swInputDimValOnCreate, false);
        Dimension(new[] { made[0] }, L / 2, -350);
        Dimension(new[] { made[0], made[1] }, -350, W / 2);
        for (int i = 4; i < made.Count; i++) Dimension(new[] { made[0], made[i] }, L + 150 + 120 * (i - 4), (lines[i][1]) / 2);
        sm.InsertSketch(true);
        var layout = (Feature)doc.FeatureByPositionReverse(0);
        layout.Name = "Frame layout";

        var sel = (SelectionMgr)doc.SelectionManager;
        var groups = new List<StructuralMemberGroup>();
        for (int i = 1; i <= lines.Count; i++)
        {
            doc.ClearSelection2(true);
            doc.Extension.SelectByID2("Line" + i + "@Frame layout", "EXTSKETCHSEGMENT", 0, 0, 0, false, 0, null, 0);
            var seg = (SketchSegment)sel.GetSelectedObject6(1, -1);
            var g = (StructuralMemberGroup)fm.CreateStructuralMemberGroup();
            g.Segments = new SketchSegment[] { seg };   // typed arrays: SolidWorks refuses plain object arrays here
            g.Angle = 0;
            groups.Add(g);
        }
        doc.ClearSelection2(true);
        var members = (Feature)fm.InsertStructuralWeldment5(Profile, (int)swConnectedSegmentsOption_e.swConnectedSegments_SimpleCut,
                                                            true, groups.ToArray(), Size);
        if (members == null) throw new Exception("SolidWorks made no structural members");
        members.Name = "Channels C6x10.5";
    }

    static void Dimension(SketchSegment[] segments, double x, double y)
    {
        doc.ClearSelection2(true);
        foreach (var s in segments) s.Select4(true, null);
        doc.AddDimension2(M(x), M(y), 0);
        doc.ClearSelection2(true);
    }

    // Lugs: a 16 mm plate at each corner, standing on the frame with a hole for a shackle. Sketched on planes normal to X
    // at the frame's two ends and extruded 16 mm inwards as separate bodies.
    static void Lugs()
    {
        double L = P("length"), W = P("width"), d = P("depth");
        double t = p["lug"][0], w = p["lug"][1], h = p["lug"][2], holeZ = p["lug"][3], holeD = p["lug"][4], cy = p["lug"][5];
        var fm = doc.FeatureManager;

        // planes at x = 0 and x = L - t; the lugs extrude towards +X from each
        doc.ClearSelection2(true);
        doc.Extension.SelectByID2("Right Plane", "PLANE", 0, 0, 0, false, 0, null, 0);
        var far = (Feature)fm.InsertRefPlane((int)swRefPlaneReferenceConstraints_e.swRefPlaneReferenceConstraint_Distance, M(L - t), 0, 0, 0, 0);
        far.Name = "Lug plane, far end";
        foreach (var plane in new[] { "Right Plane", "Lug plane, far end" })
        {
            doc.ClearSelection2(true);
            doc.Extension.SelectByID2(plane, "PLANE", 0, 0, 0, false, 0, null, 0);
            doc.SketchManager.InsertSketch(true);
            var sketch = (Sketch)doc.SketchManager.ActiveSketch;
            var toSketch = (MathTransform)sketch.ModelToSketchTransform;
            doc.SketchManager.AddToDB = true; // no snapping to the channels' edges
            foreach (var y in new[] { cy, W - cy })
            {
                // corners and hole centre in skid coordinates, mapped to the sketch
                var a = ToSketch(toSketch, 0, y - w / 2, d);
                var b = ToSketch(toSketch, 0, y + w / 2, d + h);
                var c = ToSketch(toSketch, 0, y, d + holeZ);
                doc.SketchManager.CreateCornerRectangle(a[0], a[1], 0, b[0], b[1], 0);
                doc.SketchManager.CreateCircleByRadius(c[0], c[1], 0, M(holeD / 2));
            }
            doc.SketchManager.AddToDB = false;
            doc.SketchManager.InsertSketch(true);
            var f = fm.FeatureExtrusion3(true, false, false, (int)swEndConditions_e.swEndCondBlind, 0, M(t), 0,
                                         false, false, false, false, 0, 0, false, false, false, false,
                                         false, true, true, (int)swStartConditions_e.swStartSketchPlane, 0, false);
            if (f == null) throw new Exception("lug extrusion failed on " + plane);
            ((Feature)f).Name = plane == "Right Plane" ? "Lifting lugs, near end" : "Lifting lugs, far end";
            if (!Within(t)) // extruded the wrong way: flip it
            {
                var data = (ExtrudeFeatureData2)((Feature)f).GetDefinition();
                data.AccessSelections(doc, null);
                data.ReverseDirection = !data.ReverseDirection;
                ((Feature)f).ModifyDefinition(data, doc, null);
            }
        }
    }

    static double[] ToSketch(MathTransform toSketch, double x, double y, double z)
    {
        var mu = (MathUtility)sw.GetMathUtility();
        var pt = (MathPoint)mu.CreatePoint(new[] { M(x), M(z), -M(y) });
        var s = (double[])((MathPoint)pt.MultiplyTransform(toSketch)).ArrayData;
        return s;
    }

    // all bodies inside x = 0..L: true once the lugs extrude inwards
    static bool Within(double t)
    {
        double L = P("length");
        foreach (Body2 b in Bodies())
        {
            var bb = (double[])b.GetBodyBox();
            if (bb[0] < -1e-6 || bb[3] > M(L) + 1e-6) return false;
        }
        return true;
    }

    static IEnumerable<Body2> Bodies()
    {
        var bodies = (object[])((PartDoc)doc).GetBodies2((int)swBodyType_e.swSolidBody, true);
        return bodies == null ? new Body2[0] : bodies.Cast<Body2>();
    }

    static void Finish(string partPath)
    {
        ((PartDoc)doc).SetMaterialPropertyName2("", "SOLIDWORKS Materials", "ASTM A36 Steel");
        doc.ForceRebuild3(false);

        // cut list: keep it up to date, and describe the plates (the channels take the profile's description)
        Feature f = (Feature)doc.FirstFeature();
        while (f != null)
        {
            if (f.GetTypeName2() == "SolidBodyFolder")
            {
                var folder = (BodyFolder)f.GetSpecificFeature2();
                folder.SetAutomaticCutList(true);
                folder.SetAutomaticUpdate(true);
                folder.UpdateCutList();
            }
            f = (Feature)f.GetNextFeature();
        }
        doc.ForceRebuild3(false);
        f = (Feature)doc.FirstFeature();
        while (f != null)
        {
            if (f.GetTypeName2() == "CutListFolder")
            {
                var folder = (BodyFolder)f.GetSpecificFeature2();
                var bodies = (object[])folder.GetBodies();
                if (bodies != null && bodies.Length > 0)
                {
                    var bb = (double[])((Body2)bodies[0]).GetBodyBox();
                    bool plate = (bb[3] - bb[0]) < 0.05; // lugs are 16 mm in X
                    var props = f.CustomPropertyManager;
                    if (plate)
                    {
                        if (((PartDoc)doc).FeatureByName("Lifting lug") == null) f.Name = "Lifting lug";
                        props.Add3("Description", (int)swCustomInfoType_e.swCustomInfoText, "LIFTING LUG, PL 16 x 120 x 110, A36",
                                   (int)swCustomPropertyAddOption_e.swCustomPropertyReplaceValue);
                    }
                }
            }
            f = (Feature)f.GetNextFeature();
        }

        // only the layout's dimensions go on the drawing, not the lug plates' depths or the plane's offset
        f = (Feature)doc.FirstFeature();
        while (f != null)
        {
            for (var dd = (DisplayDimension)f.GetFirstDisplayDimension(); dd != null; dd = (DisplayDimension)f.GetNextDisplayDimension(dd))
                dd.MarkedForDrawing = ((Dimension)dd.GetDimension2(0)).FullName.Contains("@Frame layout@");
            f = (Feature)f.GetNextFeature();
        }

        // hide the lug plane; the layout sketch stays shown so the drawing can take its dimensions, and is hidden there
        doc.ClearSelection2(true);
        doc.Extension.SelectByID2("Lug plane, far end", "PLANE", 0, 0, 0, false, 0, null, 0);
        doc.BlankRefGeom();
        doc.ClearSelection2(true);
        var info = doc.Extension.CustomPropertyManager[""];
        info.Add3("Description", (int)swCustomInfoType_e.swCustomInfoText, "PUMP SKID BASE FRAME",
                  (int)swCustomPropertyAddOption_e.swCustomPropertyReplaceValue);
        doc.ShowNamedView2("*Isometric", -1);
        doc.ViewZoomtofit2();
        int errors = 0, warnings = 0;
        bool saved = doc.Extension.SaveAs3(partPath, (int)swSaveAsVersion_e.swSaveAsCurrentVersion,
                                           (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, null, ref errors, ref warnings);
        Console.WriteLine("SAVED " + saved + " " + partPath + " errors=" + errors + " warnings=" + warnings);

        // report: each body, in skid coordinates, and the cut list
        foreach (var b in Bodies())
        {
            var bb = (double[])b.GetBodyBox();
            Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "BODY {0}|{1:F1}|{2:F1}|{3:F1}|{4:F1}|{5:F1}|{6:F1}",
                b.Name, bb[0] * 1000, bb[3] * 1000, -bb[5] * 1000, -bb[2] * 1000, bb[1] * 1000, bb[4] * 1000));
        }
        var mass = (MassProperty)doc.Extension.CreateMassProperty();
        Console.WriteLine(string.Format(CultureInfo.InvariantCulture, "MASS {0:F1}", mass.Mass));
        f = (Feature)doc.FirstFeature();
        while (f != null)
        {
            if (f.GetTypeName2() == "CutListFolder")
            {
                var folder = (BodyFolder)f.GetSpecificFeature2();
                string length, desc, resolved; bool wasResolved, linked;
                var props = f.CustomPropertyManager;
                props.Get6("LENGTH", false, out length, out resolved, out wasResolved, out linked);
                string len = resolved;
                props.Get6("Description", false, out desc, out resolved, out wasResolved, out linked);
                Console.WriteLine("CUT " + f.Name + "|" + folder.GetBodyCount() + "|" + len + "|" + resolved);
            }
            f = (Feature)f.GetNextFeature();
        }
    }
}
