class ApplicationController < ActionController::Base
  protect_from_forgery with: :exception
  # Serialize only local POST writers. The sqlite3 native busy waiter can
  # retain MRI's GVL while another thread still needs it to finish COMMIT.
  # Cross-process correctness comes from IMMEDIATE transactions and constraints.
  SQLITE_WRITER = Mutex.new
  around_action :queue_sqlite_write, if: -> { request.post? }

  # Rails follows StatementInvalid#cause. Do not hide other database errors.
  rescue_from SQLite3::BusyException do
    response.set_header("Retry-After", "1")
    render json: {error: "数据库繁忙，请稍后重试"}, status: 503
  end
  rescue_from ActiveRecord::RecordNotFound do
    render json: {error: "记录不存在"}, status: 404
  end
  rescue_from ActiveRecord::RecordNotUnique, ActiveRecord::StaleObjectError do
    render json: {error: "状态已变化，请刷新"}, status: 409
  end
  rescue_from ActiveRecord::RecordInvalid, ArgumentError, ActionController::ParameterMissing do
    render json: {error: "字段不合法，请检查数字及范围"}, status: 422
  end
  private
  def queue_sqlite_write
    SQLITE_WRITER.synchronize { yield }
  end

  def natural!(field)
    raw=params.require(field).to_s
    raise ArgumentError unless raw.match?(/\A(?:0|[1-9][0-9]{0,7})\z/)
    Integer(raw,10)
  end
  def respond_ok(payload)
    respond_to do |f|
      f.json {render json: payload}
      f.html {redirect_to root_path, status: :see_other, notice: "更新已保存"}
    end
  end
end
