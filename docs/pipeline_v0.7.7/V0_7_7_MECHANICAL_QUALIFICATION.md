# Licensed F1 explicit-void mechanics

The original F1 labels carry matrix and fiber-like solids. Void interiors contain no continuum elements. Their boundary nodes belong to adjoining solid elements. For X loading, the categorical field is rotated 90 degrees counterclockwise into the already verified Y loading frame. This maps the original positive X direction to positive solver Y without changing pixel geometry. Nominal stress uses the original full square envelope. Both model directions retain one transverse pin for the connected F1 solid and otherwise permit free lateral movement.

The H2 extraction disposition is **scalar**. The registered stress metric qualified as Q95. Area weighting uses native element volumes at constant thickness, with matrix-only von Mises ETABLE values and separate native phase energy and axial stress. Each accepted case passed licensed independent readback. The one-point route retains actual full endpoint fields and the five-point route uses independent solved equilibria. Mesh changes describe observed numerical sensitivity.

| Case | Direction | Mesh | Extraction | Verified | Modulus (MPa) | Matrix Q95 ratio |
| --- | --- | ---: | --- | --- | ---: | ---: |
| F00 | X | 1 | full | True | 2153.495 | 1.2661 |
| F00 | X | 2 | full | True | 2105.703 | 1.2939 |
| F00 | X | 2 | scalar | True | 2105.703 | 1.2939 |
| F00 | Y | 1 | full | True | 2093.278 | 1.2974 |
| F00 | Y | 2 | full | True | 2047.258 | 1.3263 |
| F00 | Y | 2 | scalar | True | 2047.258 | 1.3263 |
| F05 | X | 1 | full | True | 2186.514 | 1.2571 |
| F05 | X | 2 | full | True | 2138.266 | 1.2870 |
| F05 | X | 2 | scalar | True | 2138.266 | 1.2870 |
| F05 | X | 3 | full | True | 2118.967 | 1.2995 |
| F05 | Y | 1 | full | True | 2072.041 | 1.3058 |
| F05 | Y | 2 | full | True | 2027.990 | 1.3340 |
| F05 | Y | 2 | scalar | True | 2027.990 | 1.3340 |
| F05 | Y | 3 | full | True | 2010.359 | 1.3468 |
| F09 | X | 1 | full | True | 2162.155 | 1.2781 |
| F09 | X | 2 | full | True | 2114.652 | 1.3029 |
| F09 | Y | 1 | full | True | 2069.652 | 1.3183 |
| F09 | Y | 2 | full | True | 2024.614 | 1.3487 |
| reference | X | 1 | full | True | 2304.845 | 1.1990 |
| reference | X | 2 | full | True | 2222.897 | 1.2465 |
| reference | X | 2 | scalar | True | 2222.897 | 1.2465 |
| reference | X | 3 | full | True | 2190.927 | 1.2673 |
| reference | Y | 1 | full | True | 2230.445 | 1.2311 |
| reference | Y | 2 | full | True | 2158.151 | 1.2623 |
| reference | Y | 2 | scalar | True | 2158.151 | 1.2623 |
| reference | Y | 3 | full | True | 2130.024 | 1.2814 |
