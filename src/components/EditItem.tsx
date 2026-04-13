import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';

const MATERIALS = ["plastic", "metal", "glass", "wood", "leather", "denim", "cotton", "canvas", "synthetic", "mixed"] as const;

const EditItem: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const item = useLiveQuery(() => db.items.get(id || ''));

  const [formData, setFormData] = useState({
    name: '',
    description: '',
    tags: '',
    color: '',
    material: 'mixed' as typeof MATERIALS[number],
    purchaseDate: '',
    purchasePrice: '0',
    weight: ''
  });

  useEffect(() => {
    if (item) {
      setFormData({
        name: item.name,
        description: item.description || '',
        tags: item.tags.join(', '),
        color: item.color,
        material: item.material as any,
        purchaseDate: new Date(item.purchaseDate).toISOString().split('T')[0],
        purchasePrice: item.purchasePrice.toString(),
        weight: item.weight?.toString() || ''
      });
    }
  }, [item]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !item) return;

    try {
      await db.items.update(id, {
        name: formData.name,
        description: formData.description,
        tags: formData.tags.split(',').map(t => t.trim()).filter(t => t !== ''),
        color: formData.color,
        material: formData.material,
        purchaseDate: new Date(formData.purchaseDate).getTime(),
        purchasePrice: parseFloat(formData.purchasePrice) || 0,
        weight: parseFloat(formData.weight) || undefined
      });
      navigate(`/item/${id}`);
    } catch (error) {
      console.error('Update error:', error);
      alert('Failed to update item');
    }
  };

  if (item === undefined) return <div className="p-8 text-center text-slate-500 font-bold animate-pulse">Loading...</div>;

  return (
    <div className="max-w-2xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-black text-slate-900 tracking-tight">Edit Item</h2>
        <Link to={`/item/${id}`} className="text-slate-400 hover:text-slate-600 font-bold text-sm uppercase tracking-widest">
          Cancel
        </Link>
      </div>

      <form onSubmit={handleSubmit} className="bg-white p-8 rounded-3xl shadow-xl border border-slate-100 space-y-6">
        <div>
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Item Name</label>
          <input
            type="text"
            required
            value={formData.name}
            onChange={e => setFormData(prev => ({ ...prev, name: e.target.value }))}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          />
        </div>

        <div>
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Description</label>
          <textarea
            rows={3}
            value={formData.description}
            onChange={e => setFormData(prev => ({ ...prev, description: e.target.value }))}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-medium transition-all"
            placeholder="Add some details about this item..."
          />
        </div>

        <div>
          <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Tags (comma separated)</label>
          <input
            type="text"
            value={formData.tags}
            onChange={e => setFormData(prev => ({ ...prev, tags: e.target.value }))}
            className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
          />
        </div>

        <div className="grid grid-cols-2 gap-6">
          <div>
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Color</label>
            <input
              type="text"
              value={formData.color}
              onChange={e => setFormData(prev => ({ ...prev, color: e.target.value }))}
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            />
          </div>
          <div>
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Material</label>
            <select
              value={formData.material}
              onChange={e => setFormData(prev => ({ ...prev, material: e.target.value as any }))}
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            >
              {MATERIALS.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-6">
          <div className="col-span-1">
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Weight (kg)</label>
            <input
              type="number"
              step="0.01"
              value={formData.weight}
              onChange={e => setFormData(prev => ({ ...prev, weight: e.target.value }))}
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            />
          </div>
          <div className="col-span-1">
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Price (€)</label>
            <input
              type="number"
              step="0.01"
              value={formData.purchasePrice}
              onChange={e => setFormData(prev => ({ ...prev, purchasePrice: e.target.value }))}
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all"
            />
          </div>
          <div className="col-span-1">
            <label className="block text-xs font-black text-slate-400 uppercase tracking-widest mb-2">Date</label>
            <input
              type="date"
              value={formData.purchaseDate}
              onChange={e => setFormData(prev => ({ ...prev, purchaseDate: e.target.value }))}
              className="w-full rounded-2xl border-slate-100 bg-slate-50 focus:bg-white focus:border-blue-500 focus:ring-4 focus:ring-blue-50 border p-4 font-bold transition-all text-xs"
            />
          </div>
        </div>

        <button
          type="submit"
          className="w-full bg-blue-600 hover:bg-blue-700 text-white font-black py-5 rounded-3xl shadow-xl shadow-blue-100 transition-all active:scale-[0.98] uppercase tracking-widest"
        >
          Save Changes
        </button>
      </form>
    </div>
  );
};

export default EditItem;
