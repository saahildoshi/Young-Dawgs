"""Compile the revised paper in its own artifact directory."""
from scripts import v080_build
from scripts.v080_recalculate import ROOT
from scripts.v081_native import RUN


def build():
    v080_build.PAPER=ROOT/'manuscript/v0.8.1'
    v080_build.RUN=RUN
    v080_build.compile_documents()


if __name__=='__main__':
    build()
