// The base frame's drawing in SolidWorks: an A3 sheet in third-angle projection with plan, front and right views at
// 1:25, a pictorial view, the weldment cut list with balloons, the layout dimensions and notes. Then a PDF and an image.
//
//   Drawing.exe <base-frame.SLDPRT> <output folder>

using System;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

static class Drawing
{
    const string Template = @"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\data\templates\iso.drwdot";
    const string SheetFormat = @"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\lang\english\sheetformat\a3 - iso.slddrt";
    const string CutListTemplate = @"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\lang\english\cut list.sldwldtbt";

    static SldWorks sw;

    static int Main(string[] args)
    {
        string part = Path.GetFullPath(args[0]);
        string outDir = Path.GetFullPath(args[1]);
        string drawingPath = Path.Combine(outDir, "base-frame.SLDDRW");
        sw = (SldWorks)Marshal.GetActiveObject("SldWorks.Application");
        CloseIfOpen(drawingPath);

        int err = 0, warn = 0;
        sw.OpenDoc6(part, (int)swDocumentTypes_e.swDocPART, (int)swOpenDocOptions_e.swOpenDocOptions_Silent, "", ref err, ref warn);
        var doc = (ModelDoc2)sw.NewDocument(Template, (int)swDwgPaperSizes_e.swDwgPaperA3size, 0.42, 0.297);
        var dwg = (DrawingDoc)doc;
        var sheet = (Sheet)dwg.GetCurrentSheet();
        dwg.SetupSheet6(sheet.GetName(), (int)swDwgPaperSizes_e.swDwgPaperA3size, (int)swDwgTemplates_e.swDwgTemplateCustom,
                        1, 20, false, SheetFormat, 0.42, 0.297, "Default", true, 0, 0, 0, 0, 0, 0);  // false: third angle

        // millimetres (the template is in inches), whole numbers on dimensions
        doc.Extension.SetUserPreferenceInteger((int)swUserPreferenceIntegerValue_e.swUnitSystem,
                                               (int)swUserPreferenceOption_e.swDetailingNoOptionSpecified, (int)swUnitSystem_e.swUnitSystem_MMGS);
        doc.Extension.SetUserPreferenceInteger((int)swUserPreferenceIntegerValue_e.swDetailingLinearDimPrecision,
                                               (int)swUserPreferenceOption_e.swDetailingNoOptionSpecified, 0);

        // views: plan above the front view, right view to its right (third angle); pictorial top right
        var plan = (View)dwg.CreateDrawViewFromModelView3(part, "*Top", 0.105, 0.200, 0);
        var front = (View)dwg.CreateDrawViewFromModelView3(part, "*Front", 0.105, 0.105, 0);
        var right = (View)dwg.CreateDrawViewFromModelView3(part, "*Right", 0.275, 0.105, 0);
        var iso = (View)dwg.CreateDrawViewFromModelView3(part, "*Isometric", 0.335, 0.250, 0);
        foreach (var v in new[] { plan, front, right }) { v.UseSheetScale = 0; v.ScaleDecimal = 1.0 / 20; }
        iso.UseSheetScale = 0;
        iso.ScaleDecimal = 1.0 / 40;
        iso.SetDisplayMode3(false, (int)swDisplayMode_e.swHIDDEN_GREYED, false, true);
        plan.SetName2("Plan");
        front.SetName2("Front");
        right.SetName2("Right");
        iso.SetName2("Pictorial");
        sheet = (Sheet)dwg.GetCurrentSheet();
        sheet.SetScale(1, 20, false, false);  // the title block's scale reads the sheet's
        doc.ForceRebuild3(false);
        var box = new[] { plan, front, right, iso }.ToDictionary(v => v.GetName2(), v => (double[])v.GetOutline()); // before annotations

        // dimensions from the frame's layout sketch, set out round the plan: length below, width left, the cross
        // channels' webs from the front on the right
        doc.ClearSelection2(true);
        doc.Extension.SelectByID2("Plan", "DRAWINGVIEW", 0, 0, 0, false, 0, null, 0);
        dwg.InsertModelAnnotations3((int)swImportModelItemsSource_e.swImportModelItemsFromEntireModel,
                                    (int)swInsertAnnotation_e.swInsertDimensionsMarkedForDrawing, false, false, false, true);
        var o = box["Plan"];
        int k = 0;
        for (var dd = (DisplayDimension)plan.GetFirstDisplayDimension5(); dd != null; dd = (DisplayDimension)dd.GetNext5())
        {
            double mm = ((Dimension)dd.GetDimension2(0)).GetSystemValue2("") * 1000;
            var ann = (Annotation)dd.GetAnnotation();
            if (Math.Abs(mm - 2600) < 1) ann.SetPosition2((o[0] + o[2]) / 2, o[1] - 0.010, 0);
            else if (Math.Abs(mm - 2400) < 1) ann.SetPosition2(o[0] - 0.010, (o[1] + o[3]) / 2, 0);
            else ann.SetPosition2(o[2] + 0.008 + 0.009 * k++, o[1] + mm / 20000 / 2, 0);
        }
        // the layout sketch gave its dimensions; hide its lines in every view
        foreach (var name in new[] { "Plan", "Front", "Right", "Pictorial" })
        {
            doc.ClearSelection2(true);
            if (doc.Extension.SelectByID2("Frame layout@base-frame@" + name, "SKETCH", 0, 0, 0, false, 0, null, 0)) doc.BlankSketch();
        }
        doc.ClearSelection2(true);

        // cut list under the pictorial view, with narrower columns, and balloons on the pictorial view
        var cutList = iso.InsertWeldmentTable(false, 0.215, 0.205, (int)swBOMConfigurationAnchorType_e.swBOMConfigurationAnchor_TopLeft,
                                              "", CutListTemplate);
        Console.WriteLine("cut list table: " + (cutList != null));
        if (cutList != null)
        {
            var table = (TableAnnotation)cutList;
            double[] widths = { 0.014, 0.012, 0.092, 0.020 };
            for (int c = 0; c < Math.Min(widths.Length, table.ColumnCount); c++) table.SetColumnWidth(c, widths[c], 0);
        }
        doc.ClearSelection2(true);
        doc.Extension.SelectByID2("Pictorial", "DRAWINGVIEW", 0, 0, 0, false, 0, null, 0);
        var opts = dwg.CreateAutoBalloonOptions();
        opts.Layout = (int)swBalloonLayoutType_e.swDetailingBalloonLayout_Square;
        opts.IgnoreMultiple = true;
        opts.Style = (int)swBalloonStyle_e.swBS_Circular;
        opts.Size = (int)swBalloonFit_e.swBF_2Chars;
        var balloons = (object[])dwg.AutoBalloon5(opts);
        Console.WriteLine("balloons: " + (balloons == null ? 0 : balloons.Length));
        doc.ClearSelection2(true);

        // view labels
        Label(doc, box["Plan"], "PLAN  1:20", 0.020);
        Label(doc, box["Front"], "FRONT  1:20", 0.004);
        Label(doc, box["Right"], "RIGHT  1:20", 0.004);
        Label(doc, box["Pictorial"], "PICTORIAL  1:40", 0.006);
        string[] notes =
        {
            "NOTES",
            "1. WELDMENT OF AISC C6x10.5 CHANNEL, ASTM A36, FROM THE SOLIDWORKS PROFILE LIBRARY. LUGS PL16, ASTM A36.",
            "2. LENGTHS IN THE CUT LIST ARE CUT LENGTHS: CHANNELS BUTT AGAINST THE FLANGE TOES, NO MITRES.",
            "3. WELD SIZES, LUG CAPACITY AND ANCHORAGE ARE FOR A STRUCTURAL DESIGN TO SET: NONE HAS BEEN DONE.",
            "4. SAME FRAME AS SHEET 2 OF THE AUTOCAD DRAWINGS (CWPS-GA-002). DESIGN CASE ONLY: NOT FOR CONSTRUCTION.",
        };
        for (int i = 0; i < notes.Length; i++) Text(doc, notes[i], 0.020, 0.050 - i * 0.0055, i == 0 ? 0.0035 : 0.0025, false);

        // title block fields read the drawing's custom properties
        var props = doc.Extension.CustomPropertyManager[""];
        foreach (var kv in new[] { new[] { "Title", "CHILLED-WATER PUMP SKID - BASE FRAME" }, new[] { "DrawnBy", "V. OKIKI" },
                                   new[] { "DrawnDate", "2026-12-07" }, new[] { "Description", "BASE FRAME WELDMENT" },
                                   new[] { "PartNo", "CWPS-SW-001" }, new[] { "Revision", "A" } })
            props.Add3(kv[0], (int)swCustomInfoType_e.swCustomInfoText, kv[1], (int)swCustomPropertyAddOption_e.swCustomPropertyReplaceValue);

        doc.ForceRebuild3(false);
        doc.ViewZoomtofit2();
        bool saved = doc.Extension.SaveAs3(drawingPath, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, null, ref err, ref warn);
        Console.WriteLine("SAVED " + saved + " " + drawingPath + " errors=" + err);
        // PDF, then a 300 dpi image of the sheet. The image settings are SolidWorks-wide preferences, so they are put
        // back as they were afterwards.
        var capture = new[] { swUserPreferenceIntegerValue_e.swTiffScreenOrPrintCapture, swUserPreferenceIntegerValue_e.swTiffPrintDPI,
                              swUserPreferenceIntegerValue_e.swTiffPrintScaleFactor };
        var before = capture.Select(c => sw.GetUserPreferenceIntegerValue((int)c)).ToArray();
        foreach (var ext in new[] { ".pdf", ".png" })
        {
            if (ext == ".png")
            {
                sw.SetUserPreferenceIntegerValue((int)capture[0], 1);    // print capture, not the screen
                sw.SetUserPreferenceIntegerValue((int)capture[1], 300);
                sw.SetUserPreferenceIntegerValue((int)capture[2], 100);
            }
            string target = Path.Combine(outDir, "base-frame-drawing" + ext);
            bool ok = doc.Extension.SaveAs3(target, 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, null, ref err, ref warn);
            Console.WriteLine("EXPORT " + ok + " " + target + " errors=" + err);
        }
        for (int i = 0; i < capture.Length; i++) sw.SetUserPreferenceIntegerValue((int)capture[i], before[i]);
        return 0;
    }

    // a label under a view's outline (xmin, ymin, xmax, ymax on the sheet, metres)
    static void Label(ModelDoc2 doc, double[] o, string text, double below)
    {
        Text(doc, text, (o[0] + o[2]) / 2, o[1] - below, 0.0035);
    }

    static void Text(ModelDoc2 doc, string text, double x, double y, double height, bool centre = true)
    {
        var note = (Note)((DrawingDoc)doc).CreateText2(text, x, y, 0, height, 0);
        if (note != null && centre)
        {
            var ann = (Annotation)note.GetAnnotation();
            note.SetTextJustification((int)swTextJustification_e.swTextJustificationCenter);
        }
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
