# F1 parametric geometry generator

F1 is a single unaugmented 256 × 256 C/PEEK microscopy field from Fernhout Dataset I. Preparation reproduced the RGB values of the source TIFF and the native categorical mask. Phase pixel counts are matrix 34,585, transverse fiber sections 29,668, and void 1,283. The commercial or experimental properties of this particular field remain unmeasured here. The original image and evaluator labels contain no visualization overlay or scale bar. Physical pixel calibration is unavailable.

The researcher-adapted Python generator derives from the authenticated F1_C_02 revision 1 answer. It samples whole void candidates, retains a connected four-neighbor solid spanning both axes, and packs cross-sections to an exact phase census. Four controls change radius dispersion, spatial organization of circular-section centers, spacing of void lobes, and preference for fiber placement near pores. The circular construction inherits uncertainty in the approximate source annotation.

An initial geometry screening exposed disconnected solid islands. The amended generator rejects unacceptable whole void candidates before packing, and its production geometry cohort uses new seeds. The original draft, arrays, and disposition are retained in the prequalification directory. Calibration, development, and held-out seed lists stayed separate and unchanged.
