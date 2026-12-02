"""
Pytest configuration and compatibility shims for gltest.direct:
1. Windows fd-0 pipe shim: prevents WinError 32 when gltest.direct unlinks a
   temp file that is still dup2'd to fd 0.
2. Legacy GenVM (py-genlayer:1jb45...) shims for gltest 0.30.2+: restores
   `genlayer.py.storage`, `genlayer.gl.vm`, and `genlayer.gl.message` hooks
   while preserving standard behavior for v0.6+ contracts.
"""

import os
import sys


def _install_win32_fd0_pipe_shim() -> None:
    if sys.platform != "win32":
        return

    import gltest.direct.loader as _loader

    def _inject_message_to_fd0_win32(vm) -> None:
        try:
            from genlayer.py import calldata
            from genlayer.py.types import Address
        except ImportError:
            try:
                import genlayer.calldata as calldata
                from genlayer.types import Address
            except ImportError:
                return

        sender_addr = vm.sender
        if isinstance(sender_addr, bytes):
            sender_addr = Address(sender_addr)

        contract_addr = vm._contract_address
        if isinstance(contract_addr, bytes):
            contract_addr = Address(contract_addr)

        origin_addr = vm.origin
        if isinstance(origin_addr, bytes):
            origin_addr = Address(origin_addr)

        message_data = {
            "contract_address": contract_addr,
            "sender_address": sender_addr,
            "origin_address": origin_addr,
            "stack": [],
            "value": vm._value,
            "datetime": vm._datetime,
            "is_init": False,
            "chain_id": vm._chain_id,
            "entry_kind": 0,
            "entry_data": b"",
            "entry_stage_data": None,
        }
        encoded = calldata.encode(message_data)

        r_fd, w_fd = os.pipe()
        try:
            os.write(w_fd, encoded)
        finally:
            os.close(w_fd)

        original_stdin = os.dup(0)
        vm._original_stdin_fd = original_stdin
        os.dup2(r_fd, 0)
        os.close(r_fd)

    _loader._inject_message_to_fd0 = _inject_message_to_fd0_win32


def _install_legacy_genvm_direct_shims() -> None:
    import gltest.direct.loader as _loader
    import gltest.direct.sdk_compat as _sdk_compat
    import gltest.direct.vm as _vm_mod
    import gltest.direct.wasi_mock as _wasi_mock

    _orig_import_calldata = _sdk_compat.import_calldata
    _orig_import_types = _sdk_compat.import_types

    def _import_calldata_compat():
        try:
            return _orig_import_calldata()
        except ImportError:
            from genlayer.py import calldata

            return calldata

    def _import_types_compat():
        try:
            return _orig_import_types()
        except ImportError:
            from genlayer.py import types as sdk_types

            return sdk_types

    _sdk_compat.import_calldata = _import_calldata_compat
    _sdk_compat.import_types = _import_types_compat
    _wasi_mock.import_calldata = _import_calldata_compat
    _loader.import_address = lambda: _import_types_compat().Address
    _loader.import_lazy = lambda: _import_types_compat().Lazy

    _orig_allocate = _loader._allocate_contract
    _orig_patch_nondet = _loader._patch_run_nondet_for_direct_mode
    _orig_refresh_msg = _vm_mod.VMContext._refresh_gl_message
    _orig_run_validator = _vm_mod.VMContext.run_validator

    def _allocate_contract_compat(contract_cls, vm, *args, **kwargs):
        try:
            from genlayer.py.storage import ROOT_SLOT_ID
            from genlayer.py.storage._internal.generate import (
                ORIGINAL_INIT_ATTR,
                _storage_build,
                Lit,
            )

            td = _storage_build(contract_cls, {})
            assert not isinstance(td, Lit)
            slot = vm._storage.get_store_slot(ROOT_SLOT_ID)
            instance = td.get(slot, 0)

            init = getattr(td, "cls", None)
            if init is None:
                init = getattr(contract_cls, "__init__", None)
            else:
                init = getattr(init, "__init__", None)
            if init is not None:
                if hasattr(init, ORIGINAL_INIT_ATTR):
                    init = getattr(init, ORIGINAL_INIT_ATTR)
                init(instance, *args, **kwargs)
            return instance
        except ImportError:
            return _orig_allocate(contract_cls, vm, *args, **kwargs)

    def _patch_nondet_compat() -> None:
        try:
            import genlayer.gl.vm as gl_vm
            from genlayer.py.types import Lazy
        except ImportError:
            _orig_patch_nondet()
            return

        if getattr(gl_vm, "_direct_mode_patched", False):
            return

        def _direct_run_nondet(leader_fn, validator_fn, /, **kwargs):
            from gltest.direct import wasi_mock

            vm = wasi_mock.get_vm()
            if vm._check_pickling:
                _loader._validate_pickling(leader_fn, "leader_fn")
                _loader._validate_pickling(validator_fn, "validator_fn")
            vm._in_nondet = True
            try:
                result = leader_fn()
            finally:
                vm._in_nondet = False
            vm._captured_validators.append((result, leader_fn, validator_fn))
            return result

        def _direct_run_nondet_unsafe(leader_fn, validator_fn, /):
            from gltest.direct import wasi_mock

            vm = wasi_mock.get_vm()
            vm._in_nondet = True
            try:
                result = leader_fn()
            finally:
                vm._in_nondet = False
            vm._captured_validators.append((result, leader_fn, validator_fn))
            return result

        _direct_run_nondet.lazy = lambda lf, vf, /, **kw: Lazy(
            lambda: _direct_run_nondet(lf, vf, **kw)
        )
        _direct_run_nondet_unsafe.lazy = lambda lf, vf, /: Lazy(
            lambda: _direct_run_nondet_unsafe(lf, vf)
        )

        gl_vm.run_nondet = _direct_run_nondet
        gl_vm.run_nondet_unsafe = _direct_run_nondet_unsafe
        gl_vm._direct_mode_patched = True

    def _refresh_msg_compat(self) -> None:
        if "genlayer.gl" not in sys.modules:
            _orig_refresh_msg(self)
            return
        try:
            gl = sys.modules["genlayer.gl"]
            from genlayer.py.types import Address, u256

            sender = self.sender
            if sender is not None and not isinstance(sender, Address):
                if isinstance(sender, bytes):
                    sender = Address(sender)
                elif hasattr(sender, "as_bytes"):
                    sender = Address(sender.as_bytes)

            origin = self.origin
            if origin is not None and not isinstance(origin, Address):
                if isinstance(origin, bytes):
                    origin = Address(origin)
                elif hasattr(origin, "as_bytes"):
                    origin = Address(origin.as_bytes)

            if hasattr(gl, "message_raw") and gl.message_raw is not None:
                gl.message_raw["sender_address"] = sender
                gl.message_raw["origin_address"] = origin
                gl.message_raw["datetime"] = self._datetime

            if hasattr(gl, "message") and gl.message is not None:
                gl.message = gl.MessageType(
                    contract_address=gl.message.contract_address,
                    sender_address=sender,
                    origin_address=origin,
                    value=u256(self._value),
                    chain_id=u256(self._chain_id),
                )
        except ImportError:
            _orig_refresh_msg(self)

    def _run_validator_compat(
        self,
        *,
        leader_result=_vm_mod._sentinel,
        leader_error=None,
        index: int = -1,
    ) -> bool:
        if "genlayer.gl" not in sys.modules:
            return _orig_run_validator(
                self,
                leader_result=leader_result,
                leader_error=leader_error,
                index=index,
            )
        if not self._captured_validators:
            raise RuntimeError("No validator captured.")
        stored_result, _leader_fn, validator_fn = self._captured_validators[index]
        import genlayer.gl.vm as gl_vm

        if leader_error is not None:
            wrapped = gl_vm.UserError(message=str(leader_error))
        elif leader_result is not _vm_mod._sentinel:
            wrapped = gl_vm.Return(calldata=leader_result)
        else:
            wrapped = gl_vm.Return(calldata=stored_result)
        return validator_fn(wrapped)

    _loader._allocate_contract = _allocate_contract_compat
    _loader._patch_run_nondet_for_direct_mode = _patch_nondet_compat
    _vm_mod.VMContext._refresh_gl_message = _refresh_msg_compat
    _vm_mod.VMContext.run_validator = _run_validator_compat


_install_win32_fd0_pipe_shim()
_install_legacy_genvm_direct_shims()
