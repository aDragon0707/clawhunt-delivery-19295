# Independent business implementation. Claim the row with one conditional update.
class Lot < ActiveRecord::Base
  has_one :inspection
  validates :quantity, numericality: { only_integer: true, greater_than: 0 }

  def quota
    groups, rem = quantity.divmod(20)
    (groups + (rem.zero? ? 0 : 1)).clamp([quantity, 5].min, quantity)
  end

  def snapshot
    {code: code, product: product, quantity: quantity, state: state, checked: checked,
     faults: faults, lock_version: lock_version, quota: quota}
  end

  def record!(count, bad, revision)
    result = bad <= count.div(50) ? 'pass' : 'hold'
    accepted = self.class.transaction do
      n = Lot.where(id: id, state: 'pending', lock_version: revision, quantity: quantity)
             .update_all(checked: count, faults: bad, state: result,
                         updated_at: Time.current, lock_version: revision + 1)
      raise ActiveRecord::Rollback if n != 1
      raise ArgumentError unless count.between?(quota, quantity) && bad.between?(0, count)
      Inspection.create!(lot_id: id, checked: count, faults: bad, result: result)
      true
    end
    reload if accepted
    !!accepted
  end
end