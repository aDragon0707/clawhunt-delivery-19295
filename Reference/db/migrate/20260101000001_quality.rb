class Quality < ActiveRecord::Migration[7.2]
 def change
  create_table :lots do |t|
   t.string :code,null:false
   t.string :product,null:false
   t.integer :quantity,null:false
   t.string :state,default:'pending',null:false
   t.integer :checked
   t.integer :faults
   t.integer :lock_version,default:0,null:false
   t.timestamps
  end
  add_index :lots,:code,unique:true
  create_table :inspections do |t|
   t.references :lot,index:{unique:true},foreign_key:true,null:false
   t.integer :checked,null:false
   t.integer :faults,null:false
   t.string :result,null:false
   t.timestamps
  end
 end
end
