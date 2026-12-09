"""Optional PySCF CPU workloads. No PySCF import during registry construction."""
from .registry import Case
from unittest.mock import patch

PYSCF_VERSION = "2.15.0"

# Fixed synthetic geometries, Angstrom. Do not optimize during benchmarks.
H2 = [["H",0.,0.,-0.37],["H",0.,0.,0.37]]
CO2 = [["O",0.,0.,-1.16],["C",0.,0.,0.],["O",0.,0.,1.16]]
BENZENE = [
    ["C",1.397,0.,0.],["C",0.6985,1.209837,0.],
    ["C",-0.6985,1.209837,0.],["C",-1.397,0.,0.],
    ["C",-0.6985,-1.209837,0.],["C",0.6985,-1.209837,0.],
    ["H",2.477,0.,0.],["H",1.2385,2.145145,0.],
    ["H",-1.2385,2.145145,0.],["H",-2.477,0.,0.],
    ["H",-1.2385,-2.145145,0.],["H",1.2385,-2.145145,0.],
]


def prepare(p):
    from pyscf import gto
    mol = gto.M(atom=[(a[0],tuple(a[1:])) for a in p["geometry"]],
                unit="Angstrom",basis=p["basis"],charge=0,spin=0,
                symmetry=False,cart=False,verbose=0,max_memory=p["max_memory_mb"])
    return p,mol


def make_scf(mol,p,method,reference=False):
    from pyscf import scf,dft
    mf = scf.RHF(mol) if method=="rhf" else dft.RKS(mol)
    mf.verbose=0
    mf.chkfile=None
    mf.max_cycle=p["max_cycle"]
    mf.conv_tol=p["conv_tol"]/100 if reference else p["conv_tol"]
    mf.conv_tol_grad=1e-7 if reference else 1e-6
    mf.init_guess="1e" if reference else "minao"
    mf.direct_scf=True
    mf.direct_scf_tol=1e-13
    if method!="rhf":
        mf.xc=p["xc"]
        mf.grids.level=p["grid_level"]
        mf.grids.prune=dft.gen_grid.nwchem_prune
        mf.small_rho_cutoff=0.
    return mf


def observed_scf(mf, observation):
    """Capture cache presence after each actual J/K call, without phase timers."""
    original=mf.get_jk
    events=[]
    def observed(*args,**kwargs):
        result=original(*args,**kwargs)
        eri=getattr(mf,"_eri",None)
        events.append(int(eri.nbytes) if hasattr(eri,"nbytes") else None)
        return result
    with patch.object(mf,"get_jk",observed):
        mf.kernel()
    observation["jk_cache_bytes"]=events


def observed_mp2(solver,observation):
    original=solver.ao2mo
    events=[]
    def observed(*args,**kwargs):
        eris=original(*args,**kwargs)
        ovov=getattr(eris,"ovov",None)
        storage=type(ovov).__module__+"."+type(ovov).__name__ if ovov is not None else None
        # Store only metadata; never hold an extra reference to the integrals.
        events.append(storage)
        return eris
    with patch.object(solver,"ao2mo",observed):
        solver.kernel(with_t2=True)
    observation["mp2_ovov_storage"]=events


def solve_scf(mf,p,observation,method):
    if p.get("path_observation")=="jk-cache-and-ovov-v1":
        observed_scf(mf,observation.setdefault(method,{}))
    else:
        mf.kernel()


def scf_compute(data):
    p,mol=data
    # Both full SCF solves are timed; molecule construction is not.
    hf=make_scf(mol,p,"rhf")
    observation={}
    solve_scf(hf,p,observation,"rhf")
    ks=make_scf(mol,p,"rks")
    solve_scf(ks,p,observation,"rks")
    return (data,hf,ks,observation) if observation else (data,hf,ks)


def scf_metrics(mf,mol):
    import numpy as np
    if not mf.converged or not np.isfinite(mf.e_tot):
        return None
    s=mf.get_ovlp()
    c=mf.mo_coeff
    dm=mf.make_rdm1()
    grad=mf.get_grad(c,mf.mo_occ)
    out={"energy_hartree":float(mf.e_tot),
         "electron_count_error":float(abs(np.trace(dm@s)-mol.nelectron)),
         "orthogonality_error":float(np.linalg.norm(c.T@s@c-np.eye(c.shape[1]))),
         "orbital_gradient_norm":float(np.linalg.norm(grad))}
    if not np.isfinite(list(out.values())).all():
        return None
    return out


def verify_scf(mf,mol,p,method):
    import math
    metrics=scf_metrics(mf,mol)
    if metrics is None:
        return {"passed":False,"reason":"scf_not_converged_or_nonfinite"}
    ref=make_scf(mol,p,method,reference=True)
    ref.kernel()
    if not ref.converged or not math.isfinite(ref.e_tot):
        return {"passed":False,"reason":"reference_scf_not_converged"}
    err=abs(metrics["energy_hartree"]-float(ref.e_tot))
    return {"passed":err<=p["energy_tol"] and metrics["electron_count_error"]<=1e-7
                     and metrics["orthogonality_error"]<=1e-7
                     and metrics["orbital_gradient_norm"]<=1e-5,
            **metrics,"reference_energy_hartree":float(ref.e_tot),
            "energy_error_hartree":err,"energy_tolerance_hartree":p["energy_tol"]}


def scf_validate(result):
    (p,mol),hf,ks=result[:3]
    h=verify_scf(hf,mol,p,"rhf")
    k=verify_scf(ks,mol,p,"rks")
    return {"passed":bool(h["passed"] and k["passed"]),
            "rhf":h,"rks":k,"basis_functions":int(mol.nao_nr()),
            "electrons":int(mol.nelectron),
            **({"chemistry_path":result[3]} if len(result)==4 else {})}


def mp2_compute(data):
    from pyscf import mp
    p,mol=data
    hf=make_scf(mol,p,"rhf")
    observation={}
    solve_scf(hf,p,observation,"rhf")
    if not hf.converged:
        return data,hf,None
    solver=mp.MP2(hf,frozen=None)
    solver.verbose=0
    solver.max_memory=p["max_memory_mb"]
    if observation:
        observed_mp2(solver,observation)
        return data,hf,solver,observation
    solver.kernel(with_t2=True)
    return data,hf,solver


def explicit_mp2_energy(mol,hf):
    """Independent closed-shell contraction, all electrons; AO->MO via PySCF."""
    import numpy as np
    from pyscf import ao2mo
    occ=hf.mo_coeff[:,hf.mo_occ>0]
    vir=hf.mo_coeff[:,hf.mo_occ==0]
    eo=hf.mo_energy[hf.mo_occ>0]
    ev=hf.mo_energy[hf.mo_occ==0]
    nocc,nvir=len(eo),len(ev)
    g=ao2mo.general(mol,(occ,vir,occ,vir),compact=False)
    g=g.reshape(nocc,nvir,nocc,nvir).transpose(0,2,1,3)
    d=eo[:,None,None,None]+eo[None,:,None,None]-ev[None,None,:,None]-ev[None,None,None,:]
    if not np.isfinite(d).all() or np.min(np.abs(d))<1e-10:
        raise ValueError("invalid_mp2_denominator")
    return float(np.sum(g*(2*g-g.swapaxes(2,3))/d))


def mp2_validate(result):
    import numpy as np
    (p,mol),hf,solver=result[:3]
    if solver is None or not np.isfinite(solver.e_corr):
        return {"passed":False,"reason":"hf_or_mp2_failed"}
    h=verify_scf(hf,mol,p,"rhf")
    ref=explicit_mp2_energy(mol,hf)
    corr=float(solver.e_corr)
    total=float(solver.e_tot)
    if not np.isfinite([ref,corr,total]).all():
        return {"passed":False,"reason":"nonfinite_energy"}
    err=abs(corr-ref)
    accounting=abs(total-(float(hf.e_tot)+corr))
    return {"passed":h["passed"] and corr<=1e-10 and err<=p["energy_tol"]
                     and accounting<=1e-9,
            "rhf":h,"correlation_energy_hartree":corr,"total_energy_hartree":total,
            "reference_correlation_hartree":ref,"correlation_error_hartree":err,
            "energy_accounting_error_hartree":accounting,
            "energy_tolerance_hartree":p["energy_tol"],
            "basis_functions":int(mol.nao_nr()),"electrons":int(mol.nelectron),
            **({"chemistry_path":result[3]} if len(result)==4 else {})}


def chemistry_cases():
    result=[]
    configs={"smoke":("h2",H2,"sto-3g",128,256),
             "quick":("co2",CO2,"cc-pvdz",384,768),
             "standard":("benzene",BENZENE,"cc-pvdz",2048,4096)}
    for profile,(name,geometry,basis,memory,estimate) in configs.items():
        p={"molecule":name,"geometry":geometry,"basis":basis,
           "charge":0,"spin":0,"units":"Angstrom","max_memory_mb":memory,
           "max_cycle":100,"conv_tol":1e-9,"energy_tol":1e-6,
           "xc":"b3lyp","grid_level":3,"pyscf_version":PYSCF_VERSION}
        revision=3 if profile=="standard" else 2
        if revision==3:
            p["path_observation"]="jk-cache-and-ovov-v1"
        result.append(Case("CH01",revision,"quantum-chemistry",profile,
                           "rhf-rks-b3lyp","float64","pyscf",p,
                           prepare,scf_compute,scf_validate,
                           estimated_bytes=estimate*1024**2))
        result.append(Case("CH02",revision,"quantum-chemistry",profile,
                           "rhf-conventional-rmp2","float64","pyscf",p,
                           prepare,mp2_compute,mp2_validate,
                           estimated_bytes=estimate*1024**2))
    return tuple(result)
