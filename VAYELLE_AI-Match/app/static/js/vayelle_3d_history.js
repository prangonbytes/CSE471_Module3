/**
 * VAYELLE — Full 3D Studio Undo/Redo Snapshot Manager
 */
(function (global) {
  'use strict';

  var MAX_HISTORY = 40;

  function cloneJson(obj) {
    try {
      return JSON.parse(JSON.stringify(obj));
    } catch (e) {
      return obj;
    }
  }

  function Vayelle3DHistory() {
    this._stack = [];
    this._index = -1;
    this._onChange = null;
  }

  Vayelle3DHistory.prototype.init = function (opts) {
    opts = opts || {};
    this._onChange = opts.onChange || null;
    this.clear();
    return this;
  };

  Vayelle3DHistory.prototype.clear = function () {
    this._stack = [];
    this._index = -1;
    this._emit();
  };

  Vayelle3DHistory.prototype.push = function (snapshot) {
    if (!snapshot) return;
    var snap = cloneJson(snapshot);
    var serialized = JSON.stringify(snap);
    if (this._index >= 0 && JSON.stringify(this._stack[this._index]) === serialized) {
      return;
    }
    if (this._index < this._stack.length - 1) {
      this._stack = this._stack.slice(0, this._index + 1);
    }
    this._stack.push(snap);
    if (this._stack.length > MAX_HISTORY) {
      this._stack.shift();
    }
    this._index = this._stack.length - 1;
    this._emit();
  };

  Vayelle3DHistory.prototype.canUndo = function () {
    return this._index > 0;
  };

  Vayelle3DHistory.prototype.canRedo = function () {
    return this._index >= 0 && this._index < this._stack.length - 1;
  };

  Vayelle3DHistory.prototype.undo = function () {
    if (!this.canUndo()) return null;
    this._index -= 1;
    this._emit();
    return cloneJson(this._stack[this._index]);
  };

  Vayelle3DHistory.prototype.redo = function () {
    if (!this.canRedo()) return null;
    this._index += 1;
    this._emit();
    return cloneJson(this._stack[this._index]);
  };

  Vayelle3DHistory.prototype._emit = function () {
    if (typeof this._onChange === 'function') {
      this._onChange({
        canUndo: this.canUndo(),
        canRedo: this.canRedo(),
        count: this._stack.length,
        index: this._index
      });
    }
  };

  global.Vayelle3DHistory = new Vayelle3DHistory();
})(window);
