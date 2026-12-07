;;; Drafting for the chilled-water pump skid: two A3 sheets in one drawing.
;;;
;;;   Sheet 1 (layout GA): general arrangement. Plan, front and side elevations at 1:25 and a pictorial view, whose
;;;   outlines python -m skid.autocad projects from the 3D model; this file adds the centre lines, dimensions, balloons,
;;;   parts list, notes and title block.
;;;   Sheet 2 (layout FRAME): fabrication drawing of the base frame, drawn here from the channel's dimensions: plan,
;;;   front elevation, section A-A, two details at 1:5 and a cut list.
;;;
;;; Run by the core console on skid-views.dxf after skid-data.lsp (which sets the *NAME* variables used below). Model
;;; space is full size, in millimetres; annotation in model space is sized by the dimension style's scale.

;;; Small helpers -----------------------------------------------------------------------------------------------------

(setq *PS* nil) ; extra group codes for paper-space entities: set while drawing on a layout

(defun p2 (x y) (list (float x) (float y) 0.0))
(defun px (p dx dy) (p2 (+ (car p) dx) (+ (cadr p) dy)))
(defun nth-ext (k) (nth k *EXT*)) ; 0 front, 1 plan, 2 side, 3 pictorial: (x0 y0 x1 y1)

(defun mk (type rest) (entmake (append (list (cons 0 type)) *PS* rest)))

(defun line (a b lay) (mk "LINE" (list (cons 8 lay) (cons 10 a) (cons 11 b))))

(defun pline (pts closed lay / lst)
  (setq lst (list '(100 . "AcDbEntity") (cons 8 lay) '(100 . "AcDbPolyline") (cons 90 (length pts))
                  (cons 70 (if closed 1 0))))
  (foreach p pts (setq lst (append lst (list (cons 10 (list (car p) (cadr p)))))))
  (mk "LWPOLYLINE" lst)
  (entlast))

(defun rect (x0 y0 x1 y1 lay) (pline (list (p2 x0 y0) (p2 x1 y0) (p2 x1 y1) (p2 x0 y1)) T lay))

(defun circle (c r lay) (mk "CIRCLE" (list (cons 8 lay) (cons 10 c) (cons 40 (float r)))) (entlast))

(defun solid3 (a b c lay) (mk "SOLID" (list (cons 8 lay) (cons 10 a) (cons 11 b) (cons 12 c) (cons 13 c))))

;; hj: 0 left, 1 centre, 2 right; vj: 0 baseline, 1 bottom, 2 middle, 3 top
(defun text (pt h str hj vj lay)
  (mk "TEXT" (list '(100 . "AcDbEntity") (cons 8 lay) '(100 . "AcDbText") (cons 10 pt) (cons 40 (float h))
                   (cons 1 str) (cons 7 "SKID") (cons 72 hj) (cons 11 pt) '(100 . "AcDbText") (cons 73 vj))))

(defun mtext (pt width h str lay / lst)
  (setq lst (list '(100 . "AcDbEntity") (cons 8 lay) '(100 . "AcDbMText") (cons 10 pt) (cons 40 (float h))
                  (cons 41 (float width)) '(71 . 1) (cons 7 "SKID")))
  (while (> (strlen str) 250)
    (setq lst (append lst (list (cons 3 (substr str 1 250)))) str (substr str 251)))
  (mk "MTEXT" (append lst (list (cons 1 str)))))

(defun layout-names (/ out)
  (foreach g (dictsearch (namedobjdict) "ACAD_LAYOUT")
    (if (and (= (car g) 3) (/= (cdr g) "Model")) (setq out (cons (cdr g) out))))
  (reverse out))

(defun join (strings sep / out)
  (setq out (car strings))
  (foreach s (cdr strings) (setq out (strcat out sep s)))
  out)

(defun layer (name colour ltype lw plot)
  (command "_.-LAYER" "_M" name "_C" colour name "_L" ltype name "_LW" lw name "")
  (if (not plot) (command "_.-LAYER" "_P" "_N" name "")))

(defun dimstyle (name scale dec)
  (setvar "DIMSCALE" scale) (setvar "DIMTXT" 2.5) (setvar "DIMASZ" 2.5) (setvar "DIMEXO" 1.0)
  (setvar "DIMEXE" 1.5) (setvar "DIMGAP" 0.8) (setvar "DIMDLI" 7.0) (setvar "DIMTAD" 1) (setvar "DIMJUST" 0)
  (setvar "DIMTIH" 0) (setvar "DIMTOH" 0) (setvar "DIMDEC" dec) (setvar "DIMZIN" 8) (setvar "DIMLUNIT" 2)
  (setvar "DIMDSEP" ".") (setvar "DIMTXSTY" "SKID") (setvar "DIMCLRD" 256) (setvar "DIMCLRE" 256)
  (setvar "DIMCLRT" 256) (setvar "DIMATFIT" 3) (setvar "DIMTMOVE" 0) (setvar "DIMTOFL" 1) (setvar "DIMLFAC" 1.0)
  (setvar "DIMLDRBLK" "_DOT")
  (command "_.-DIMSTYLE" "_S" name))

(defun use-dimstyle (name) (command "_.-DIMSTYLE" "_R" name))

;; A linear dimension between a and b with its line through pos; dir "_H" or "_V"; txt nil for the measured value
(defun dim (a b pos dir txt)
  (setvar "CLAYER" "A-DIMS")
  (if txt
    (command "_.DIMLINEAR" "_non" a "_non" b dir "_T" txt "_non" pos)
    (command "_.DIMLINEAR" "_non" a "_non" b dir "_non" pos)))

;; Dimensions between successive points, all on one line: horizontal at y, or vertical at x
(defun chain (pts dir at / a)
  (setq a (car pts))
  (foreach b (cdr pts)
    (if (= dir "_H")
      (dim a b (p2 (/ (+ (car a) (car b)) 2) at) "_H" nil)
      (dim a b (p2 at (/ (+ (cadr a) (cadr b)) 2)) "_V" nil))
    (setq a b)))

(defun cl (a b) (line a b "M-CNTR")) ; centre line

(defun cross-mark (c r) (cl (px c (- r) 0) (px c r 0)) (cl (px c 0 (- r)) (px c 0 r)))

;; Model point -> paper point through a viewport centred on model point mc, at paper point vc, scale 1:sc
(defun ms->ps (pt mc vc sc)
  (p2 (+ (car vc) (/ (- (car pt) (car mc)) sc)) (+ (cadr vc) (/ (- (cadr pt) (cadr mc)) sc))))

(defun viewport (x0 y0 x1 y1 mc sc / vp id)
  ;; a viewport on the current layout showing model point mc at its centre, at 1:sc
  (setvar "CLAYER" "A-VPRT")
  (command "_.MVIEW" "_non" (p2 x0 y0) "_non" (p2 x1 y1))
  (setq vp (entlast))
  (command "_.MVIEW" "_ON" vp "")
  (setq id (cdr (assoc 69 (entget vp))))
  (command "_.MSPACE")
  (if (/= (getvar "CVPORT") id) (setvar "CVPORT" id))
  (command "_.ZOOM" "_C" "_non" mc (strcat "1/" (itoa sc) "XP"))
  (command "_.PSPACE")
  (if (> (abs (- (cdr (assoc 45 (entget vp))) (* (- y1 y0) sc))) 1.0)
    (princ (strcat "
SKID WARNING: viewport " (itoa id) " is not at 1:" (itoa sc))))
  (command "_.MVIEW" "_L" "_ON" vp "")
  vp)

(defun hatch (ent pattern scale)
  (setvar "CLAYER" "M-HATC")
  (if (= pattern "SOLID")
    (command "_.-HATCH" "_P" "_S" "_S" ent "" "")
    (command "_.-HATCH" "_P" pattern scale 0 "_S" ent "" "")))

;; A table drawn with lines: rows read upwards from the header at the bottom, like a parts list over a title block
(defun table (x0 y0 widths heads rows rh th / x y w k)
  (setq y y0)
  (foreach r (cons heads rows)
    (setq x x0 k 0)
    (foreach w widths
      (rect x y (+ x w) (+ y rh) "A-TBLK")
      (text (p2 (+ x 1.2) (+ y (/ rh 2))) (if (eq r heads) (* th 0.9) th) (nth k r) 0 2 "A-TEXT")
      (setq x (+ x w) k (1+ k)))
    (setq y (+ y rh)))
  y)

;;; Drawing setup -----------------------------------------------------------------------------------------------------

(defun setup ()
  (setvar "CMDECHO" 1) (setvar "OSMODE" 0) (setvar "EXPERT" 5) (setvar "ATTREQ" 1) (setvar "ATTDIA" 0)
  (setvar "INSUNITS" 4) (setvar "LUNITS" 2) (setvar "MEASUREMENT" 1) (setvar "PSLTSCALE" 1) (setvar "MSLTSCALE" 0)
  (setvar "LTSCALE" 0.4) (setvar "LWDISPLAY" 1) (setvar "HPASSOC" 1) (setvar "LAYOUTCREATEVIEWPORT" 0)
  (setvar "INSUNITSDEFSOURCE" 4) (setvar "INSUNITSDEFTARGET" 4)
  (command "_.-LINETYPE" "_L" "CENTER,HIDDEN,PHANTOM" "acadiso.lin" "")
  (if (not (tblsearch "STYLE" "SKID"))
    (entmake '((0 . "STYLE") (100 . "AcDbSymbolTableRecord") (100 . "AcDbTextStyleTableRecord") (2 . "SKID")
               (70 . 0) (40 . 0.0) (41 . 1.0) (50 . 0.0) (71 . 0) (42 . 2.5) (3 . "isocpeur.ttf") (4 . ""))))
  ;; equipment outlines, by the model's colour groups
  (layer "M-SKID" "7" "Continuous" "0.35" T)
  (layer "M-SKID-FRAM" "5" "Continuous" "0.35" T)
  (layer "M-SKID-PIPE" "8" "Continuous" "0.35" T)
  (layer "M-SKID-VALV" "1" "Continuous" "0.35" T)
  (layer "M-SKID-PUMP" "4" "Continuous" "0.35" T)
  (layer "M-SKID-MOTR" "30" "Continuous" "0.35" T)
  (layer "M-SKID-FLEX" "250" "Continuous" "0.35" T)
  (layer "M-SKID-VESL" "3" "Continuous" "0.35" T)
  ;; drafting
  (layer "M-FRAM" "5" "Continuous" "0.35" T)     ; frame drawn on sheet 2
  (layer "M-HIDN" "8" "HIDDEN" "0.25" T)
  (layer "M-CNTR" "2" "CENTER" "0.18" T)
  (layer "M-PHAN" "9" "PHANTOM" "0.18" T)        ; equipment shown for reference
  (layer "M-SECT" "7" "Continuous" "0.50" T)     ; outlines of cut sections
  (layer "M-HATC" "8" "Continuous" "0.13" T)
  (layer "A-CUTL" "1" "PHANTOM" "0.50" T)        ; cutting plane
  (layer "A-DIMS" "3" "Continuous" "0.18" T)
  (layer "A-TEXT" "7" "Continuous" "0.25" T)
  (layer "A-BALN" "6" "Continuous" "0.25" T)
  (layer "A-TBLK" "7" "Continuous" "0.25" T)
  (layer "A-VPRT" "8" "Continuous" "0.13" nil)   ; viewport borders: not plotted
  (setvar "CLAYER" "0")
  (dimstyle "SKID-25" 25 0)
  (dimstyle "SKID-20" 20 0)
  (dimstyle "SKID-5" 5 1)
  (blocks))

(defun attdef (pt h tag prompt hj)
  (entmake (list '(0 . "ATTDEF") '(8 . "0") (cons 10 pt) (cons 40 (float h)) '(1 . "") (cons 3 prompt) (cons 2 tag)
                 '(70 . 0) '(7 . "SKID") (cons 72 hj) (cons 11 pt) '(74 . 2))))

(defun blocks ()
  (setq *PS* nil)
  ;; Balloon: 8 mm circle and an item number, inserted at the annotation scale
  (entmake '((0 . "BLOCK") (2 . "BALLOON") (70 . 2) (10 0.0 0.0 0.0)))
  (entmake '((0 . "CIRCLE") (8 . "0") (10 0.0 0.0 0.0) (40 . 4.0)))
  (attdef (p2 0 0) 3.5 "ITEM" "Item number" 1)
  (entmake '((0 . "ENDBLK")))
  ;; A3 border and title block, in paper millimetres
  (entmake '((0 . "BLOCK") (2 . "TB-A3") (70 . 2) (10 0.0 0.0 0.0)))
  (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") '(8 . "0") '(370 . 50) '(100 . "AcDbPolyline")
                 '(90 . 4) '(70 . 1) '(10 10.0 10.0) '(10 410.0 10.0) '(10 410.0 287.0) '(10 10.0 287.0)))
  (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") '(8 . "0") '(370 . 50) '(100 . "AcDbPolyline")
                 '(90 . 4) '(70 . 1) '(10 290.0 10.0) '(10 410.0 10.0) '(10 410.0 56.0) '(10 290.0 56.0)))
  (foreach y '(22.0 32.0 40.0 50.0) (entmake (list '(0 . "LINE") '(8 . "0") (cons 10 (p2 290 y)) (cons 11 (p2 410 y)))))
  (foreach x '(340.0 365.0 385.0) (entmake (list '(0 . "LINE") '(8 . "0") (cons 10 (p2 x 10)) (cons 11 (p2 x 32)))))
  (foreach lab (list (list 291.2 30.6 "DRAWING No.") (list 341.2 30.6 "SHEET") (list 366.2 30.6 "SCALE")
                     (list 386.2 30.6 "REV") (list 291.2 20.6 "DRAWN") (list 341.2 20.6 "DATE")
                     (list 366.2 20.6 "UNITS") (list 386.2 20.6 "PROJECTION"))
    (entmake (list '(0 . "TEXT") '(8 . "0") (cons 10 (p2 (car lab) (cadr lab))) '(40 . 1.6) (cons 1 (caddr lab))
                   '(7 . "SKID") '(72 . 0) (cons 11 (p2 (car lab) (cadr lab))) '(73 . 2))))
  (entmake (list '(0 . "TEXT") '(8 . "0") (cons 10 (p2 375 14.5)) '(40 . 2.5) '(1 . "mm") '(7 . "SKID") '(72 . 1)
                 (cons 11 (p2 375 14.5)) '(73 . 2)))
  ;; third-angle projection symbol: the cone's front view, then its end view to the right
  (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") '(8 . "0") '(100 . "AcDbPolyline") '(90 . 4) '(70 . 1)
                 '(10 388.0 11.5) '(10 397.0 13.5) '(10 397.0 17.5) '(10 388.0 19.5)))
  (entmake (list '(0 . "CIRCLE") '(8 . "0") (cons 10 (p2 403.5 15.5)) '(40 . 4.0)))
  (entmake (list '(0 . "CIRCLE") '(8 . "0") (cons 10 (p2 403.5 15.5)) '(40 . 2.0)))
  (attdef (p2 292 45) 4.5 "TITLE" "Title" 0)
  (attdef (p2 292 36) 3.0 "SUBTITLE" "Subtitle" 0)
  (attdef (p2 315 26) 3.0 "DWGNO" "Drawing number" 1)
  (attdef (p2 352.5 26) 2.5 "SHEET" "Sheet" 1)
  (attdef (p2 375 26) 2.5 "SCALE" "Scale" 1)
  (attdef (p2 397.5 26) 3.0 "REV" "Revision" 1)
  (attdef (p2 315 14.5) 2.5 "DRAWN" "Drawn by" 1)
  (attdef (p2 352.5 14.5) 2.2 "DATE" "Date" 1)
  (attdef (p2 350 53) 2.5 "STATUS" "Status" 1)
  (entmake '((0 . "ENDBLK"))))

(defun title-block (title subtitle dwgno sheet scale)
  (setvar "CLAYER" "A-TBLK")
  (command "_.-INSERT" "TB-A3" "_non" (p2 0 0) 1 1 0 title subtitle dwgno sheet scale "A" "V. OKIKI" "2026-12-06"
           "DESIGN CASE - NOT FOR CONSTRUCTION"))

(defun new-layout (name)
  (setvar "CTAB" name)
  (command "_.PSPACE")
  (command "_.ZOOM" "_W" "_non" (p2 -5 -5) "_non" (p2 425 302)) ; the whole sheet in view, so new viewports come on
  (setq *PS* (list '(67 . 1) (cons 410 name))))

(defun model-space () (setq *PS* nil) (setvar "CTAB" "Model"))

;;; Sheet 1: general arrangement -------------------------------------------------------------------------------------

(defun ga-model (/ f p s dy dx sc b bc r dir)
  (setq f (nth-ext 0) p (nth-ext 1) s (nth-ext 2) dy *PLANDY* dx *SIDEDX* sc *SCALE*)
  ;; centre lines
  (foreach x (list *X1* *X2*)
    (cl (p2 x 80) (p2 x (+ *ZD* 260)))                                ; front: pump discharge columns
    (cl (p2 x (+ dy *HY* -160)) (p2 x (+ dy (cadddr p) 120))))         ; plan: pumps along Y
  (cl (p2 (- (car f) 120) *ZS*) (p2 (+ *X2* 400) *ZS*))                 ; front: suction header
  (cl (p2 (- *X1* 380) *ZD*) (p2 (+ (caddr f) 120) *ZD*))               ; front: discharge header
  (cl (p2 *SEPX* 200) (p2 *SEPX* (+ *SEPTOP* 120)))                    ; front: air separator
  (cl (p2 -120 (+ dy *HY*)) (p2 (+ *L* 120) (+ dy *HY*)))               ; plan: headers
  (cl (p2 (+ dx *HY* -160) *ZS*) (p2 (+ (caddr s) 120) *ZS*))           ; side: pump shaft
  (cl (p2 (+ dx *PY*) (+ *ZS* 200)) (p2 (+ dx *PY*) (+ *ZD* 260)))      ; side: discharge riser
  (cross-mark (p2 (+ dx *HY*) *ZD*) 200)                               ; side: discharge header
  ;; dimensions
  (use-dimstyle "SKID-25")
  (chain (list (p2 0 0) (p2 *SEPX* 0) (p2 *X1* 0) (p2 *X2* 0) (p2 *L* 0)) "_H" -300)
  (dim (p2 0 0) (p2 *L* 0) (p2 (/ *L* 2) -550) "_H" nil)
  (dim (p2 0 dy) (p2 0 (+ dy *W*)) (p2 -300 (+ dy (/ *W* 2))) "_V" nil)
  (chain (list (p2 dx 0) (p2 (+ dx *HY*) 0) (p2 (+ dx *PY*) 0)) "_H" -300)
  (dim (p2 dx 0) (p2 (+ dx *W*) 0) (p2 (+ dx (/ *W* 2)) -550) "_H" nil)
  (dim (p2 dx 0) (p2 (+ dx *HY*) *ZS*) (p2 (- dx 250) (/ *ZS* 2)) "_V" "<> CL SUCTION")
  (dim (p2 dx 0) (p2 (+ dx *HY*) *ZD*) (p2 (- dx 480) (/ *ZD* 2)) "_V" "<> CL DISCHARGE")
  (dim (p2 dx 0) (p2 (+ dx *HY*) *H*) (p2 (- dx 710) (/ *H* 2)) "_V" nil)
  ;; balloons: a leader with a dot on the part, then the numbered circle
  (setvar "CLAYER" "A-BALN")
  (foreach b *BALLOONS*
    (setq bc (p2 (nth 5 b) (nth 6 b)) r (* 4.0 sc)
          dir (angle bc (p2 (nth 3 b) (nth 4 b))))
    (command "_.LEADER" "_non" (p2 (nth 3 b) (nth 4 b)) "_non" (polar bc dir r) "" "" "_N")
    (command "_.-INSERT" "BALLOON" "_non" bc sc sc 0 (itoa (car b))))
  ;; view titles
  (text (p2 (/ (+ (car f) (caddr f)) 2) (- (cadr f) 1150)) (* 3.5 sc) "%%UFRONT ELEVATION%%U  1:25" 1 2 "A-TEXT")
  (text (p2 (/ (+ (car s) (caddr s)) 2) (- (cadr s) 1150)) (* 3.5 sc) "%%URIGHT SIDE ELEVATION%%U  1:25" 1 2 "A-TEXT")
  (text (p2 (/ (+ (car p) (caddr p)) 2) (- (cadr p) 190)) (* 3.5 sc) "%%UPLAN%%U  1:25" 1 2 "A-TEXT"))

(defun ga-layout (/ f p s sc x0 x1 y0 y1 mc w h vx vy vc iso ic notes-at y)
  (new-layout "GA")
  (setq f (nth-ext 0) p (nth-ext 1) s (nth-ext 2) sc *SCALE*
        x0 (- (min (car f) (car p)) 450) x1 (+ (caddr s) (* 18 sc))
        y0 (- (cadr f) 1250) y1 (+ (cadddr p) (* 19 sc))
        mc (p2 (/ (+ x0 x1) 2) (/ (+ y0 y1) 2))
        w (/ (- x1 x0) sc) h (/ (- y1 y0) sc)
        vx (+ 12 (/ w 2)) vy (+ 12 (/ (- 273 h) 2) (/ h 2)) vc (p2 vx vy))
  (if (> w 276) (princ (strcat "\nSKID WARNING: main viewport is " (rtos w 2 0) " mm wide")))
  (viewport (- vx (/ w 2)) (- vy (/ h 2)) (+ vx (/ w 2)) (+ vy (/ h 2)) mc sc)
  ;; pictorial view, top right
  (setq iso (nth-ext 3) ic (p2 (/ (+ (car iso) (caddr iso)) 2) (/ (+ (cadr iso) (cadddr iso)) 2)))
  (viewport 290 158 410 287 ic *ISOSCALE*)
  (text (p2 350 162) 2.5 "PICTORIAL VIEW (NOT TO SCALE)" 1 2 "A-TEXT")
  ;; notes, in the space above the side elevation
  (setq notes-at (ms->ps (p2 (- (car s) 150) (cadddr p)) mc vc sc))
  (text notes-at 3.5 "NOTES" 0 3 "A-TEXT")
  (mtext (px notes-at 0 -7) (- 286 (car notes-at)) 2.2 (join *NOTES* "\\P") "A-TEXT")
  ;; parts list over the title block
  (setq y (table 290 58 '(10 94 16) '("ITEM" "DESCRIPTION" "QTY") (mapcar '(lambda (r) (list (car r) (cadr r) (caddr r))) *PARTS*) 5.0 2.0))
  (text (p2 350 (+ y 3)) 2.5 "PARTS LIST" 1 2 "A-TEXT")
  (title-block "CHILLED-WATER PUMP SKID" "GENERAL ARRANGEMENT" "CWPS-GA-001" "1 OF 2" "AS SHOWN"))

;;; Sheet 2: base frame ------------------------------------------------------------------------------------------------

(setq *FX* 0.0 *FY* -12000.0) ; frame plan origin in model space; the other views sit around it

(defun channel-profile (u0 v0 dirn / d bf tw tf s)
  ;; C section with its back at u0 and its toes towards dirn (+1 or -1)
  (setq d (nth 0 *CH*) bf (nth 1 *CH*) tw (nth 2 *CH*) tf (nth 3 *CH*) s dirn)
  (pline (list (p2 u0 v0) (p2 (+ u0 (* s bf)) v0) (p2 (+ u0 (* s bf)) (+ v0 tf)) (p2 (+ u0 (* s tw)) (+ v0 tf))
               (p2 (+ u0 (* s tw)) (+ v0 (- d tf))) (p2 (+ u0 (* s bf)) (+ v0 (- d tf))) (p2 (+ u0 (* s bf)) (+ v0 d))
               (p2 u0 (+ v0 d)))
         T "M-SECT"))

(defun frame-plan (/ ox oy d bf tw L W lt lw yc o pt)
  (setq ox *FX* oy *FY* d (nth 0 *CH*) bf (nth 1 *CH*) tw (nth 2 *CH*) L *L* W *W*
        lt (nth 0 *LUG*) lw (nth 1 *LUG*))
  (defun pt (x y) (p2 (+ ox x) (+ oy y)))
  (setq o (pt 0 0))
  ;; channels seen from above: top flanges, with the web's inner face hidden underneath
  (rect (+ ox 0) (+ oy 0) (+ ox L) (+ oy bf) "M-FRAM")
  (line (pt 0 tw) (pt L tw) "M-HIDN")
  (rect (+ ox 0) (+ oy (- W bf)) (+ ox L) (+ oy W) "M-FRAM")
  (line (pt 0 (- W tw)) (pt L (- W tw)) "M-HIDN")
  (rect (+ ox 0) (+ oy bf) (+ ox bf) (+ oy (- W bf)) "M-FRAM")
  (line (pt tw bf) (pt tw (- W bf)) "M-HIDN")
  (rect (+ ox (- L bf)) (+ oy bf) (+ ox L) (+ oy (- W bf)) "M-FRAM")
  (line (pt (- L tw) bf) (pt (- L tw) (- W bf)) "M-HIDN")
  (foreach yc *CROSS*
    (rect (+ ox bf) (+ oy (- yc (/ bf 2))) (+ ox (- L bf)) (+ oy (+ yc (/ bf 2))) "M-FRAM")
    (line (pt bf (+ (- yc (/ bf 2)) tw)) (pt (- L bf) (+ (- yc (/ bf 2)) tw)) "M-HIDN")
    (cl (pt -150 yc) (pt (+ L 150) yc)))
  ;; lifting lugs at the corners, on top of the frame
  (foreach x (list 0.0 (- L lt))
    (foreach yy (list (- (nth 5 *LUG*) (/ lw 2)) (- W (nth 5 *LUG*) (/ lw 2)))
      (rect (+ ox x) (+ oy yy) (+ ox x lt) (+ oy yy lw) "M-FRAM")))
  ;; equipment footprints for reference
  (foreach b (append *PLATES* *STANDS*)
    (rect (+ ox (nth 0 b)) (+ oy (nth 1 b)) (+ ox (nth 2 b)) (+ oy (nth 3 b)) "M-PHAN"))
  (foreach x (list *X1* *X2*) (cl (pt x -150) (pt x (+ W 150))))
  ;; cutting plane A-A through the middle, looking towards -X
  (setvar "CLAYER" "A-CUTL")
  (line (pt (/ L 2) -260) (pt (/ L 2) (+ W 260)) "A-CUTL")
  (foreach yy (list -260 (+ W 260))
    (line (pt (/ L 2) yy) (pt (- (/ L 2) 260) yy) "M-SECT")
    (solid3 (pt (- (/ L 2) 300) yy) (pt (- (/ L 2) 220) (+ yy 30)) (pt (- (/ L 2) 220) (- yy 30)) "M-SECT")
    (text (pt (- (/ L 2) 160) (+ yy (if (< yy 0) -90 90))) 70 "A" 1 2 "A-TEXT"))
  ;; dimensions
  (use-dimstyle "SKID-20")
  (chain (list (pt 0 W) (pt *X1* W) (pt *X2* W) (pt L W)) "_H" (+ oy W 330))
  (dim (pt 0 W) (pt L W) (pt (/ L 2) (+ W 580)) "_H" nil)
  (chain (append (list (pt 0 0)) (mapcar '(lambda (yc) (pt 0 yc)) *CROSS*) (list (pt 0 W))) "_V" (+ ox -330))
  (dim (pt 0 0) (pt 0 W) (pt -580 (/ W 2)) "_V" nil)
  (text (pt (/ L 4) -330) 70 "%%UPLAN%%U  1:20" 1 2 "A-TEXT"))

(defun frame-front (/ ox oy d tf L lt lh hz hr pt)
  ;; front elevation, below the plan: the front channel's web, flanges hidden behind it, lugs on top
  (setq ox *FX* oy (- *FY* 1050) d (nth 0 *CH*) tf (nth 3 *CH*) L *L*
        lt (nth 0 *LUG*) lh (nth 2 *LUG*) hz (nth 3 *LUG*) hr (/ (nth 4 *LUG*) 2))
  (defun pt (x y) (p2 (+ ox x) (+ oy y)))
  (rect (+ ox 0) (+ oy 0) (+ ox L) (+ oy d) "M-FRAM")
  (line (pt 0 tf) (pt L tf) "M-HIDN")
  (line (pt 0 (- d tf)) (pt L (- d tf)) "M-HIDN")
  (foreach x (list 0.0 (- L lt))
    (rect (+ ox x) (+ oy d) (+ ox x lt) (+ oy d lh) "M-FRAM")
    (line (pt x (+ d hz hr)) (pt (+ x lt) (+ d hz hr)) "M-HIDN")
    (line (pt x (+ d hz (- hr))) (pt (+ x lt) (+ d hz (- hr))) "M-HIDN")
    (cl (pt (- x 40) (+ d hz)) (pt (+ x lt 40) (+ d hz))))
  (use-dimstyle "SKID-20")
  (chain (list (pt L 0) (pt L d) (pt L (+ d lh))) "_V" (+ ox L 260))
  (dim (pt L 0) (pt L (+ d lh)) (pt (+ L 500) (/ (+ d lh) 2)) "_V" nil)
  (text (pt (/ L 4) -260) 70 "%%UFRONT ELEVATION%%U  1:20" 1 2 "A-TEXT"))

(defun frame-section (/ ox oy d bf tw tf W lw lh hz hr cy gaps u0 segs a pt)
  ;; section A-A, looking towards -X: long and cross channels cut (filled), the end channel and lugs beyond
  (setq ox (+ *FX* 5000) oy (- *FY* 1050) d (nth 0 *CH*) bf (nth 1 *CH*) tw (nth 2 *CH*) tf (nth 3 *CH*) W *W*
        lw (nth 1 *LUG*) lh (nth 2 *LUG*) hz (nth 3 *LUG*) hr (/ (nth 4 *LUG*) 2) cy (nth 5 *LUG*))
  (defun pt (x y) (p2 (+ ox x) (+ oy y)))
  (hatch (channel-profile ox oy 1) "SOLID" 1)
  (hatch (channel-profile (+ ox W) oy -1) "SOLID" 1)
  (foreach yc *CROSS* (hatch (channel-profile (+ ox (- yc (/ bf 2))) oy 1) "SOLID" 1))
  ;; beyond: the end channel's edges, broken where the cut cross channels stand in front of them
  (setq a bf segs nil)
  (foreach yc *CROSS*
    (setq segs (cons (list a (- yc (/ bf 2))) segs) a (+ yc (/ bf 2))))
  (setq segs (cons (list a (- W bf)) segs))
  (foreach sg segs
    (foreach z (list 0.0 tf (- d tf) d) (line (pt (car sg) z) (pt (cadr sg) z) "M-FRAM")))
  (foreach u (list bf (- W bf)) (line (pt u tf) (pt u (- d tf)) "M-FRAM"))
  (foreach c (list cy (- W cy))
    (rect (+ ox (- c (/ lw 2))) (+ oy d) (+ ox c (/ lw 2)) (+ oy d lh) "M-FRAM")
    (circle (pt c (+ d hz)) hr "M-FRAM")
    (cross-mark (pt c (+ d hz)) (+ hr 25)))
  (use-dimstyle "SKID-20")
  (dim (pt 0 0) (pt W 0) (pt (/ W 2) -260) "_H" nil)
  (dim (pt 0 0) (pt 0 d) (pt -260 (/ d 2)) "_V" nil)
  (text (pt (/ W 2) -520) 70 "%%USECTION A-A%%U  1:20" 1 2 "A-TEXT"))

(defun frame-details (/ ox oy d bf tw tf e lt lw lh hz hr c pt)
  (setq ox (+ *FX* 9000) oy (- *FY* 1050) d (nth 0 *CH*) bf (nth 1 *CH*) tw (nth 2 *CH*) tf (nth 3 *CH*))
  (defun pt (x y) (p2 (+ ox x) (+ oy y)))
  ;; detail B: the channel section
  (hatch (channel-profile ox oy 1) "ANSI31" 2.5)
  (use-dimstyle "SKID-5")
  (dim (pt 0 0) (pt 0 d) (pt -45 (/ d 2)) "_V" nil)
  (dim (pt 0 d) (pt bf d) (pt (/ bf 2) (+ d 40)) "_H" nil)
  (dim (pt 0 (* d 0.5)) (pt tw (* d 0.5)) (pt 30 (* d 0.5)) "_H" nil)
  (dim (pt bf d) (pt bf (- d tf)) (pt (+ bf 40) (- d 30)) "_V" nil)
  (text (pt 25 -65) 17.5 "%%UDETAIL B%%U  1:5" 1 2 "A-TEXT")
  (text (pt 25 -90) 12.5 "C6 x 10.5, ASTM A36" 1 2 "A-TEXT")
  ;; detail C: lifting lug, face and edge views
  (setq ox (+ *FX* 9300) lt (nth 0 *LUG*) lw (nth 1 *LUG*) lh (nth 2 *LUG*) hz (nth 3 *LUG*) hr (/ (nth 4 *LUG*) 2))
  (rect (+ ox 0) (+ oy 0) (+ ox lw) (+ oy lh) "M-FRAM")
  (setq c (circle (pt (/ lw 2) hz) hr "M-FRAM"))
  (cross-mark (pt (/ lw 2) hz) (+ hr 10))
  (rect (+ ox lw 60) (+ oy 0) (+ ox lw 60 lt) (+ oy lh) "M-FRAM")
  (line (pt (+ lw 60) (+ hz hr)) (pt (+ lw 60 lt) (+ hz hr)) "M-HIDN")
  (line (pt (+ lw 60) (- hz hr)) (pt (+ lw 60 lt) (- hz hr)) "M-HIDN")
  (cl (pt (+ lw 50) hz) (pt (+ lw 70 lt) hz))
  (use-dimstyle "SKID-5")
  (dim (pt 0 0) (pt lw 0) (pt (/ lw 2) -25) "_H" nil)
  (dim (pt 0 0) (pt 0 lh) (pt -25 (/ lh 2)) "_V" nil)
  (dim (pt (+ lw 60) 0) (pt (+ lw 60 lt) 0) (pt (+ lw 68) -25) "_H" nil)
  (dim (pt (+ lw 60 lt) 0) (pt (+ lw 60 lt) hz) (pt (+ lw 60 lt 25) (/ hz 2)) "_V" nil)
  (setvar "CLAYER" "A-DIMS")
  (command "_.DIMDIAMETER" (list c (polar (pt (/ lw 2) hz) (/ pi 4) hr)) "_non" (pt (+ (/ lw 2) 40) (+ hz 40)))
  (text (pt (/ (+ lw 60 lt) 2) -65) 17.5 "%%UDETAIL C%%U  1:5" 1 2 "A-TEXT")
  (text (pt (/ (+ lw 60 lt) 2) -90) 12.5 "LIFTING LUG, PL 16, ASTM A36" 1 2 "A-TEXT"))

(defun frame-layout (/ d sc x0 x1 y0 y1 mc w h vc sx0 sx1 sy0 sy1 dx0 dx1 dy0 dy1 y notes)
  (new-layout "FRAME")
  (setq d (nth 0 *CH*) sc 20
        x0 (+ *FX* -720) x1 (+ *FX* *L* 650) y0 (+ *FY* -1400) y1 (+ *FY* *W* 700)
        w (/ (- x1 x0) sc) h (/ (- y1 y0) sc) mc (p2 (/ (+ x0 x1) 2) (/ (+ y0 y1) 2)))
  (viewport 12 (- 285 h) (+ 12 w) 285 mc sc)
  ;; section A-A
  (setq sx0 (+ *FX* 5000 -350) sx1 (+ *FX* 5000 *W* 150) sy0 (- *FY* 1050 620) sy1 (- *FY* 1050 (- -320 d)))
  (viewport (+ 12 w 6) (- 285 (/ (- sy1 sy0) sc)) (+ 12 w 6 (/ (- sx1 sx0) sc)) 285
            (p2 (/ (+ sx0 sx1) 2) (/ (+ sy0 sy1) 2)) sc)
  ;; details at 1:5
  (setq dx0 (+ *FX* 8900) dx1 (+ *FX* 9300 300) dy0 (- *FY* 1050 110) dy1 (- *FY* 1050 (- -60 d)))
  (viewport (+ 12 w 6) (- 285 (/ (- sy1 sy0) sc) 4 (/ (- dy1 dy0) 5)) (+ 12 w 6 (/ (- dx1 dx0) 5))
            (- 285 (/ (- sy1 sy0) sc) 4) (p2 (/ (+ dx0 dx1) 2) (/ (+ dy0 dy1) 2)) 5)
  ;; cut list and notes
  (setq y (table 290 62 '(10 30 22 16 10 16 16) '("MARK" "DESCRIPTION" "SECTION" "LENGTH" "QTY" "kg EACH" "kg TOTAL")
                 (append *CUTS* (list (list "" "TOTAL" "" "" "" "" *MASS*))) 5.0 2.0))
  (text (p2 350 (+ y 3)) 2.5 "CUT LIST" 1 2 "A-TEXT")
  (setq notes (list "1. CHANNEL: AISC C6 x 10.5, ASTM A36 (152.4 x 51.7 mm). PLATE: ASTM A36."
                    "2. CHANNELS DRAWN WITH SQUARE CORNERS: FLANGE SLOPE AND ROOT RADII NOT SHOWN. LENGTHS ARE CUT LENGTHS."
                    "3. WELD EVERY JOINT ALL ROUND. WELD SIZES, LUG CAPACITY AND ANCHORAGE ARE FOR A STRUCTURAL DESIGN TO SET: NONE HAS BEEN DONE."
                    "4. PUMP BASEPLATES AND PIPE SUPPORT FOOTPRINTS SHOWN PHANTOM FOR REFERENCE: SEE SHEET 1."
                    (strcat "5. MASS OF FRAME AND LUGS ABOUT " *MASS* " kg, FROM NOMINAL SECTION WEIGHTS.")
                    "6. DIMENSIONS IN MILLIMETRES. DESIGN CASE ONLY: NOT FOR CONSTRUCTION."))
  (text (p2 (+ 12 w 6) (- y -2 0)) 3.5 "NOTES" 0 3 "A-TEXT")
  (mtext (p2 (+ 12 w 6) (- y 5)) (- 284 (+ 12 w 6)) 2.2 (join notes "\\P") "A-TEXT")
  (title-block "CHILLED-WATER PUMP SKID" "BASE FRAME - FABRICATION" "CWPS-GA-002" "2 OF 2" "AS SHOWN"))

;;; Output ---------------------------------------------------------------------------------------------------------------

(defun plot-pdf (name file)
  ;; A3 at 1:1; the settings are kept as the layout's page setup
  (setvar "CTAB" name)
  (command "_.-PLOT" "_Y" name "DWG To PDF.pc3" "ISO full bleed A3 (420.00 x 297.00 MM)" "_M" "_L" "_N" "_L" "1:1"
           "0,0" "_Y" "monochrome.ctb" "_Y" "_N" "_N" "_N" file "_Y" "_Y"))

(defun plot-png (name file)
  ;; a 5K image, the sheet fitted to it; the page setup is left as it was
  (setvar "CTAB" name)
  (command "_.-PLOT" "_Y" name "PublishToWeb PNG.pc3" "5K (5120.00 x 2880.00 Pixels)" "_L" "_N" "_W" "0,0" "420,297" "_F" "0,0"
           "_Y" "monochrome.ctb" "_Y" "_N" "_N" "_N" file "_N" "_Y"))

(defun skid-drawings (/ dwg work names)
  (setq dwg (car *FILES*) work (cadr *FILES*))
  (setup)
  (model-space)
  (ga-model)
  (frame-plan)
  (frame-front)
  (frame-section)
  (frame-details)
  ;; layouts: rename the one the DXF brought, add the second, remove any others
  (setq names (layout-names))
  (command "_.-LAYOUT" "_R" (car names) "GA")
  (foreach n (cdr names) (command "_.-LAYOUT" "_D" n))
  (command "_.-LAYOUT" "_N" "FRAME")
  (ga-layout)
  (frame-layout)
  (setq *PS* nil)
  (setvar "CTAB" "GA")
  (command "_.ZOOM" "_E")
  (command "_.SAVEAS" "2018" dwg)
  (plot-png "GA" (strcat work "/sheet-1-general-arrangement.png"))
  (plot-png "FRAME" (strcat work "/sheet-2-base-frame.png"))
  (plot-pdf "GA" (strcat work "/sheet-1-general-arrangement.pdf"))
  (plot-pdf "FRAME" (strcat work "/sheet-2-base-frame.pdf"))
  (setvar "CTAB" "GA")
  (command "_.QSAVE")
  (princ "\nSKID-DRAWINGS-DONE")
  (princ))
