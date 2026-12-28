import io
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from coresome import power_profiles as pp
from coresome.workloads import InstancesManager, WorkloadError

A="GPU-11111111-2222-3333-4444-555555555555"
B="GPU-11111111-2222-3333-4444-555555555556"


class Profiles(unittest.TestCase):
    def setUp(self):
        # This suite exercises the original, pre-controller host profile implementation.
        enabled = patch("coresome.thermal_host.ENABLED")
        enabled.start().exists.return_value = False
        self.addCleanup(enabled.stop)
        self.table=f"{A}|pearl|01|320\n{B}|pearl|02|320\n"
        self.limits={A:320,B:320}
        self.calls=[]
        self.profile=pp.PowerProfiles({},self.command)

    def command(self,args,*,timeout):
        if "-pl" in args:
            self.calls.append(args[2:])
            self.limits[args[2]]=int(args[-1])
            return
        return SimpleNamespace(stdout="".join(f"{u}, {w}, 100, 450\n" for u,w in self.limits.items()))

    def test_operator_bounds(self):
        self.assertEqual(pp.parse(io.StringIO(self.table),{})[A],dict(mining=320,ai=320))
        for value in (True,0,500,321,"300",300.0):
            with self.assertRaises(ValueError):
                pp.parse(io.StringIO(self.table),{A:value})
        for row in (self.table+self.table,"all|pearl|01|320",""):
            with self.assertRaises(ValueError):
                pp.parse(io.StringIO(row),{})

    @patch("coresome.power_profiles.time.sleep")
    def test_prepare_stop_recovery_resume_failure_and_idempotent_cleanup(self,_):
        with patch.object(pp,"policy",return_value=pp.parse(io.StringIO(self.table),{A:290})):
            for reason in ("stop","cancel","failure","crash"):
                self.profile.apply([A],"ai")
                self.assertEqual(self.limits,{A:290,B:320})
                self.profile.apply([A],"ai",verify_only=True)
                self.profile.apply([A],"mining")
                self.profile.apply([A],"mining")
                self.assertEqual(self.limits,{A:320,B:320},reason)
            self.assertEqual(self.calls,[[A,"-pl","290"],[A,"-pl","320"]]*4)

    def test_no_writes_without_valid_readback(self):
        manager=object.__new__(InstancesManager)
        manager.power_profiles=self.profile
        with patch.object(pp,"policy",return_value=pp.parse(io.StringIO(self.table),{})):
            for key in ("all", A):
                self.limits[A]=310
                with self.assertRaises(WorkloadError):
                    manager._apply_power([key],"ai", verify_only=True)
            self.limits.pop(B)
            with self.assertRaises(WorkloadError):
                manager._apply_power([A,B],"ai")
        self.assertFalse(self.calls)

    def test_bad_readback_cannot_become_ready(self):
        manager=object.__new__(InstancesManager)
        manager.power_profiles=self.profile
        manager._docker=lambda *a,**kw:SimpleNamespace(stdout=A)
        with patch.object(pp,"policy",return_value=pp.parse(io.StringIO(self.table),{})):
            self.limits[A]=450
            with self.assertRaises(WorkloadError):
                manager._verify_container_gpus("fixture",[A])
        self.assertFalse(self.calls)
