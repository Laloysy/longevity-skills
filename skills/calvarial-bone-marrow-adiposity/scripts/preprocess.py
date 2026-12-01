"""Parameterised upstream extraction; private temporary FreeSurfer subject only."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def extract(t1, out):
    if not t1.is_file() or not str(t1).lower().endswith((".nii", ".nii.gz", ".mgz", ".mgh")):
        raise ValueError("--t1 需要可读的 NIfTI/MGZ 文件，不接受 DICOM 文件夹或截图")
    commands = ["recon-all", "mri_watershed", "mri_convert", "mri_vol2surf",
                "fslmaths", "fslreorient2std", "matlab"]
    missing = [cmd for cmd in commands if shutil.which(cmd) is None]
    fs = os.environ.get("FREESURFER_HOME", "")
    if missing or not fs:
        raise ValueError("缺少 MRI 预处理环境：" + ", ".join(missing + ([] if fs else ["FREESURFER_HOME"])) +
                         "。需要 FreeSurfer 5.3.0、FSL 6.0.1、MATLAB R2018a（作者测试版本），或提供作者流程已提取的矩阵。")
    version = subprocess.run(["recon-all", "-version"], capture_output=True, text=True, check=True)
    if "5.3.0" not in version.stdout + version.stderr:
        raise ValueError("需要论文使用的 FreeSurfer 5.3.0；其他版本尚未核对")
    work = Path(tempfile.mkdtemp(prefix="mri-", dir=out))
    subjects = work / "subjects"
    subjects.mkdir()
    env = {**os.environ, "SUBJECTS_DIR": str(subjects), "FSLOUTPUTTYPE": "NIFTI_GZ"}
    upstream = Path(__file__).resolve().parents[1] / "references/upstream"
    with (out / "preprocess.log").open("w") as log:
        def run(*args):
            subprocess.run(list(map(str, args)), cwd=work, env=env, stdout=log,
                           stderr=subprocess.STDOUT, check=True)
        run("recon-all", "-s", "subject", "-i", t1, "-sd", subjects, "-all")
        mri = subjects / "subject/mri"
        run("mri_watershed", "-surf", "bemsurf", "-brainsurf", "brainsurf", "-useSRAS", mri / "nu.mgz", "watershedbrain.mgz")
        surfaces = list(work.glob("lh.brainsurf*"))
        if not surfaces:
            raise ValueError("watershed 未生成表面，请查看 preprocess.log")
        for f in surfaces:
            shutil.copy2(f, subjects / "subject/surf" / f.name)
        run("mri_convert", mri / "nu.mgz", "nu.nii.gz")
        run("mri_convert", mri / "aseg.mgz", "aseg.nii.gz")
        def matlab(function):
            paths = [str(upstream), str(Path(fs) / "matlab")]
            setup = ";".join("addpath('" + p.replace("'", "''") + "')" for p in paths)
            run("matlab", "-nodisplay", "-nosplash", "-r",
                setup + ";try," + function + "('subject');catch e,disp(getReport(e));exit(1);end;exit(0)")
        matlab("makeIndividualMask")
        run("mri_convert", "subject_individual_mask.mgz", "subject_individual_mask.nii.gz")
        run("fslmaths", "nu.nii.gz", "-mul", "subject_individual_mask.nii.gz", "nu_masked.nii.gz")
        run("fslreorient2std", "nu.nii.gz", "nu_reorient.nii.gz")
        run("fslreorient2std", "nu_masked.nii.gz", "nu_masked_reorient.nii.gz")
        run("mri_convert", "nu_masked_reorient.nii.gz", "nu_masked_reorient.mgz")
        for i in range(1, 51):
            step = f"{i / 2:.1f}"
            run("mri_vol2surf", "--mov", "nu_masked_reorient.mgz", "--hemi", "lh", "--noreshape", "--interp", "trilinear",
                "--surf", "brainsurf_outer_skin_surface", "--projdist", "-" + step,
                "--srchit", f"steps_{step}mm.mgz", "--o", f"steps_{step}mm.nu.mgh", "--regheader", "subject")
            run("mri_convert", f"steps_{step}mm.mgz", f"steps_{step}mm.nii.gz")
        matlab("compileLayers")
    return work / "subject_layers.csv"
